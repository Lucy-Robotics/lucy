// Copyright 2025 Lucy Robotics Team
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

#include "include/shared_memory_channel.hpp"

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <string_view>
#include <thread>
#include <utility>

namespace
{
/// POSIX shm names must start with ``/``. Xacro may pass a bare node name (``so_arm``).
std::string posix_shm_name(const std::string & node_name)
{
  if (node_name.empty() || node_name.front() == '/') {
    return node_name;
  }
  return "/" + node_name;
}

unsigned ros_domain_id()
{
  const char * env = std::getenv("ROS_DOMAIN_ID");
  if (env == nullptr) {
    return 0;
  }
  const std::string_view text(env);
  unsigned domain = 0;
  const auto [end, error] = std::from_chars(text.data(), text.data() + text.size(), domain);
  return (text.empty() || error != std::errc() || end != text.data() + text.size()) ? 0 : domain;
}

/// Directory of the instance's runtime files (lucyd sets it to ``%t/%i/shm``): each node's
/// segment is the file ``<dir>/<node>.shm``. Takes precedence over LUCY_SHM.
const char * shm_dir()
{
  const char * env = std::getenv("LUCY_SHM_DIR");
  return (env == nullptr || *env == '\0') ? nullptr : env;
}

/// Explicit segment name for multi-instance setups (multi-robot via lucyd).
/// When unset, the name is derived from the node and ROS_DOMAIN_ID.
const char * shm_override()
{
  const char * env = std::getenv("LUCY_SHM");
  return (env == nullptr || *env == '\0') ? nullptr : env;
}
}  // namespace

std::string lucy_shm_windows_name(const std::string & node_name, const std::string & shm_dir)
{
  std::string_view dir(shm_dir);
  while (!dir.empty() && (dir.back() == '/' || dir.back() == '\\')) {
    dir.remove_suffix(1);
  }
  std::uint64_t hash = 0xcbf29ce484222325ULL;  // FNV-1a 64
  for (const char c : dir) {
    hash ^= static_cast<unsigned char>(c);
    hash *= 0x100000001b3ULL;
  }
  std::string hex(16, '0');
  for (std::size_t i = hex.size(); i-- > 0; hash >>= 4) {
    hex[i] = "0123456789abcdef"[hash & 0xf];
  }
  const auto start = node_name.find_first_not_of('/');
  return "/" + (start == std::string::npos ? std::string() : node_name.substr(start)) + ".dir" +
         hex;
}

std::string lucy_shm_name(const std::string & node_name)
{
#ifdef _WIN32
  // getenv gives ANSI code page bytes and Rust hashes UTF-8: LUCY_SHM_DIR must be ASCII on
  // Windows (the Windows app enforces ASCII workspace paths, apps/windows/Core/Workspace.cs).
  if (const char * dir = shm_dir()) {
    return lucy_shm_windows_name(node_name, dir);
  }
#else
  if (const char * dir = shm_dir()) {
    std::string base(dir);
    while (base.size() > 1 && base.back() == '/') {
      base.pop_back();
    }
    const auto first = node_name.find_first_not_of('/');
    return base + "/" + (first == std::string::npos ? "" : node_name.substr(first)) + ".shm";
  }
#endif
  if (const char * override_name = shm_override()) {
    return posix_shm_name(override_name);
  }
  const auto start = node_name.find_first_not_of('/');
  const std::string node = start == std::string::npos ? "" : node_name.substr(start);
  return "/" + node + ".domain" + std::to_string(ros_domain_id());
}

SharedMemoryChannel::~SharedMemoryChannel()
{
  release();
}

namespace
{
/// Header counters that a live owner keeps moving: ``heartbeat``/``state_seq`` are
/// written by the firmware, ``command_seq`` by the ros2_control loop. If none of
/// them moved between two samples, the segment is a leftover of a crashed process
/// and may be unlinked; otherwise another live owner holds it and creation fails.
struct Liveness
{
  std::uint64_t heartbeat;
  std::uint64_t state_seq;
  std::uint64_t command_seq;
};

Liveness sample(const ActuatorSharedState * state)
{
  return {
    state->heartbeat.load(std::memory_order_acquire),
    state->state_seq.load(std::memory_order_acquire),
    state->command_seq.load(std::memory_order_acquire),
  };
}

bool operator==(const Liveness & a, const Liveness & b)
{
  return a.heartbeat == b.heartbeat && a.state_seq == b.state_seq && a.command_seq == b.command_seq;
}

/// Exclusive create, with one recovery attempt for a crash leftover. A leftover is a
/// segment whose owner pid is dead AND whose header counters do not move (no live
/// firmware, no live control loop); both probes must run before the placement new
/// below, because the placement new zeroes the header, heartbeat included, and would
/// make a live segment look stale.
std::optional<SharedMemorySegment> create_segment_exclusive(
  const std::string & shm_name, std::size_t shm_size)
{
  if (auto segment = SharedMemorySegment::create(shm_name, shm_size)) {
    return segment;
  }
  if (!SharedMemorySegment::exists(shm_name)) {
    return std::nullopt;  // creation failed for a reason other than EEXIST
  }
  if (SharedMemorySegment::has_live_owner(shm_name)) {
    return std::nullopt;  // a live creator process holds this segment
  }
  auto probe = SharedMemorySegment::open(shm_name, shm_size);
  if (!probe) {
    return std::nullopt;  // cannot inspect it: fail safe, never unlink
  }
  const auto * state = static_cast<const ActuatorSharedState *>(probe->data());
  const Liveness before = sample(state);
  std::this_thread::sleep_for(std::chrono::milliseconds(100));
  const Liveness after = sample(state);
  if (!(before == after)) {
    return std::nullopt;  // a live firmware is active on this segment
  }
  probe.reset();
  SharedMemorySegment::remove(shm_name);
  return SharedMemorySegment::create(shm_name, shm_size);
}
}  // namespace

std::optional<SharedMemoryChannel> SharedMemoryChannel::create(
  const std::string & node_name, std::size_t max_actuators)
{
  const std::string shm_name = posix_shm_name(node_name);
  const std::size_t shm_size = ActuatorSharedState::size_for(max_actuators);
  auto segment = create_segment_exclusive(shm_name, shm_size);
  if (!segment) {
    return std::nullopt;
  }

  SharedMemoryChannel channel;
  channel.node_name_ = shm_name;
  channel.actuators_state_ = new (segment->data()) ActuatorSharedState();
  channel.segment_ = std::move(segment);
  channel.actuators_state_->max_actuators = static_cast<uint32_t>(max_actuators);
  std::fill_n(
    channel.actuators_state_->payload, shm_layout::kColumns * max_actuators, 0.0f);
  std::ranges::fill(channel.actuators_state_->hw_positions(), std::nanf(""));
  channel.actuators_state_->layout_version.store(
    shm_layout::kLayoutVersion, std::memory_order_release);
  return channel;
}

SharedMemoryChannel::SharedMemoryChannel(SharedMemoryChannel && other) noexcept
: node_name_(std::move(other.node_name_)),
  actuators_state_(other.actuators_state_),
  segment_(std::move(other.segment_))
{
  other.actuators_state_ = nullptr;
}


SharedMemoryChannel & SharedMemoryChannel::operator=(SharedMemoryChannel && other) noexcept
{
  node_name_ = std::move(other.node_name_);
  actuators_state_ = other.actuators_state_;
  segment_ = std::move(other.segment_);
  other.actuators_state_ = nullptr;
  return *this;
}

void SharedMemoryChannel::release()
{
  segment_.reset();
  actuators_state_ = nullptr;
}

void SharedMemoryChannel::lock()
{
  actuators_state_->command_seq.fetch_add(1, std::memory_order_acq_rel);
}

void SharedMemoryChannel::unlock()
{
  actuators_state_->command_seq.fetch_add(1, std::memory_order_acq_rel);
}

SharedMemoryChannel::SharedMemoryChannel()
{

}
