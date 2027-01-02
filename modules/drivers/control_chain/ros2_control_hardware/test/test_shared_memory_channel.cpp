// Copyright 2026-2027 Lucy Robotics Team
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

/// @file test_shared_memory_channel.cpp
/// @brief Unit tests for the ActuatorSharedState layout and SharedMemoryChannel.
///
/// The layout is the ABI shared with the firmware (``modules/backends/hardware/common/core/src/data.rs``):
/// a 144-byte header followed by ``kArrays`` arrays of ``max_actuators`` floats,
/// in the order commands, velocities, accelerations, torque_enabled, positions,
/// temperatures, efforts, currents, loads. These tests pin that contract so a
/// change on one side fails here before it corrupts data at runtime.

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <optional>
#include <string>

#ifndef _WIN32
#include <unistd.h>
#endif

#include <gtest/gtest.h>

#include "process_env.hpp"
#include "shared_memory_channel.hpp"
#include "shared_memory_segment.hpp"

namespace
{
/// Mirrors ``SHM_PAYLOAD_OFFSET`` / ``SHM_ARRAYS`` in the firmware ``modules/backends/hardware/common/core/src/data.rs``.
constexpr std::size_t kRustPayloadOffset = 144;
constexpr std::size_t kRustArrays = 10;
/// ``size_of::<f32>()``: stride of the payload arrays.
constexpr std::size_t kRustElementSize = 4;

/// Array slot indices, in ABI order.
enum Slot : std::size_t
{
  kCommands = 0,
  kVelocities,
  kAccelerations,
  kTorqueEnabled,
  kPositions,
  kTemperatures,
  kEfforts,
  kCurrents,
  kLoads,
};

/// Raw byte offset of ``payload[slot * n + i]`` from the start of the segment.
std::size_t raw_offset(std::size_t slot, std::size_t n, std::size_t i)
{
  return kRustPayloadOffset + (slot * n + i) * kRustElementSize;
}

/// Second mapping of an existing segment, standing in for the firmware process.
class ExternalMapping
{
public:
  ExternalMapping(const std::string & name, std::size_t size)
  : segment_(SharedMemorySegment::open(name, size)),
    base_(segment_ ? static_cast<std::uint8_t *>(segment_->data()) : nullptr)
  {
  }
  ExternalMapping(const ExternalMapping &) = delete;
  ExternalMapping & operator=(const ExternalMapping &) = delete;

  bool ok() const {return base_ != nullptr;}

  float read(std::size_t offset) const
  {
    float v;
    std::memcpy(&v, base_ + offset, sizeof(v));
    return v;
  }
  void write(std::size_t offset, float v) {std::memcpy(base_ + offset, &v, sizeof(v));}
  std::uint32_t max_actuators() const
  {
    std::uint32_t v;
    std::memcpy(&v, base_ + offsetof(ActuatorSharedState, max_actuators), sizeof(v));
    return v;
  }

private:
  std::optional<SharedMemorySegment> segment_;
  std::uint8_t * base_{nullptr};
};

class SharedMemoryChannelTest : public ::testing::Test
{
protected:
  void SetUp() override
  {
    const auto * info = ::testing::UnitTest::GetInstance()->current_test_info();
    name_ = "/lucy_test_shm_" + std::to_string(process_id()) + "_" + info->name();
    SharedMemorySegment::remove(name_);
  }
  void TearDown() override {SharedMemorySegment::remove(name_);}

  std::string name_;
};
}  // namespace

// ---------------------------------------------------------------------------
// Static layout (ABI with embed-rs)
// ---------------------------------------------------------------------------

TEST(ActuatorSharedStateLayout, ArrayCountMatchesFirmware)
{
  EXPECT_EQ(ActuatorSharedState::kArrays, kRustArrays);
}

TEST(ActuatorSharedStateLayout, PayloadElementSizeMatchesFirmware)
{
  EXPECT_EQ(sizeof(ActuatorSharedState::payload[0]), kRustElementSize);
}

TEST(ActuatorSharedStateLayout, HeaderOffsetsMatchFirmware)
{
  EXPECT_EQ(offsetof(ActuatorSharedState, command_seq), 0u);
  EXPECT_EQ(offsetof(ActuatorSharedState, state_seq), 64u);
  EXPECT_EQ(offsetof(ActuatorSharedState, heartbeat), 128u);
  EXPECT_EQ(offsetof(ActuatorSharedState, max_actuators), 136u);
  EXPECT_EQ(offsetof(ActuatorSharedState, link_state), 140u);
  EXPECT_EQ(offsetof(ActuatorSharedState, payload), kRustPayloadOffset);
}

TEST(ActuatorSharedStateLayout, SizeForCoversAllArrays)
{
  // Rust: (SHM_PAYLOAD_OFFSET + 63) / 64 * 64 + SHM_ARRAYS * n * 4
  for (std::size_t n : {0u, 1u, 6u, 32u}) {
    const std::size_t rust_size =
      (kRustPayloadOffset + 63) / 64 * 64 + kRustArrays * n * kRustElementSize;
    EXPECT_EQ(ActuatorSharedState::size_for(n), rust_size) << "n=" << n;
    // The last array must end inside the segment.
    EXPECT_LE(raw_offset(kLoads, n, n), ActuatorSharedState::size_for(n)) << "n=" << n;
  }
}

// ---------------------------------------------------------------------------
// Accessor spans
// ---------------------------------------------------------------------------

class ActuatorSharedStateSpans : public ::testing::Test
{
protected:
  static constexpr std::size_t kN = 4;

  void SetUp() override
  {
    state_ = new (buffer_) ActuatorSharedState();
    state_->max_actuators = kN;
  }

  alignas(64) std::uint8_t buffer_[ActuatorSharedState::size_for(kN)] {};
  ActuatorSharedState * state_{nullptr};
};

TEST_F(ActuatorSharedStateSpans, CurrentsAndLoadsSitAtSlots7And8)
{
  EXPECT_EQ(state_->hw_currents().data(), state_->payload + kCurrents * kN);
  EXPECT_EQ(state_->hw_loads().data(), state_->payload + kLoads * kN);
  EXPECT_EQ(state_->hw_currents().size(), kN);
  EXPECT_EQ(state_->hw_loads().size(), kN);
}

TEST_F(ActuatorSharedStateSpans, VoltagesSitAtSlot9)
{
  EXPECT_EQ(state_->hw_voltages().data(), state_->payload + 9 * kN);
  EXPECT_EQ(state_->hw_voltages().size(), kN);
}

TEST_F(ActuatorSharedStateSpans, ConstAccessorsMatchMutable)
{
  const ActuatorSharedState & cstate = *state_;
  EXPECT_EQ(cstate.hw_currents().data(), state_->hw_currents().data());
  EXPECT_EQ(cstate.hw_loads().data(), state_->hw_loads().data());
  EXPECT_EQ(cstate.hw_currents().size(), kN);
  EXPECT_EQ(cstate.hw_loads().size(), kN);
}

TEST_F(ActuatorSharedStateSpans, ArraysAreContiguousAndDisjoint)
{
  const float * expected[] = {
    state_->hw_commands().data(),
    state_->hw_velocities().data(),
    state_->hw_accelerations().data(),
    state_->hw_torque_enabled().data(),
    state_->hw_positions().data(),
    state_->hw_temperatures().data(),
    state_->hw_efforts().data(),
    state_->hw_currents().data(),
    state_->hw_loads().data(),
    state_->hw_voltages().data(),
  };
  static_assert(std::size(expected) == ActuatorSharedState::kArrays);
  for (std::size_t slot = 0; slot < ActuatorSharedState::kArrays; ++slot) {
    EXPECT_EQ(expected[slot], state_->payload + slot * kN) << "slot=" << slot;
  }
}

TEST_F(ActuatorSharedStateSpans, WritingCurrentsAndLoadsLeavesOtherArraysUntouched)
{
  for (std::size_t i = 0; i < kN; ++i) {
    state_->hw_currents()[i] = 1.0f + static_cast<float>(i);
    state_->hw_loads()[i] = -1.0f - static_cast<float>(i);
  }
  for (std::size_t slot = 0; slot < kCurrents; ++slot) {
    for (std::size_t i = 0; i < kN; ++i) {
      EXPECT_EQ(state_->payload[slot * kN + i], 0.0) << "slot=" << slot << " i=" << i;
    }
  }
  for (std::size_t i = 0; i < kN; ++i) {
    EXPECT_EQ(state_->payload[kCurrents * kN + i], 1.0f + static_cast<float>(i));
    EXPECT_EQ(state_->payload[kLoads * kN + i], -1.0f - static_cast<float>(i));
  }
}

// ---------------------------------------------------------------------------
// SharedMemoryChannel over a real POSIX segment
// ---------------------------------------------------------------------------

TEST_F(SharedMemoryChannelTest, CreateZeroFillsEveryArrayButMarksPositionsUnreported)
{
  constexpr std::size_t kN = 3;
  auto channel = SharedMemoryChannel::create(name_, kN);
  ASSERT_TRUE(channel.has_value());

  ExternalMapping ext(name_, ActuatorSharedState::size_for(kN));
  ASSERT_TRUE(ext.ok());
  EXPECT_EQ(ext.max_actuators(), kN);
  for (std::size_t slot = 0; slot < ActuatorSharedState::kArrays; ++slot) {
    for (std::size_t i = 0; i < kN; ++i) {
      const float value = ext.read(raw_offset(slot, kN, i));
      if (slot == kPositions) {
        EXPECT_TRUE(std::isnan(value)) << "i=" << i;
      } else {
        EXPECT_EQ(value, 0.0) << "slot=" << slot << " i=" << i;
      }
    }
  }
}

TEST_F(SharedMemoryChannelTest, CreateClearsStaleCurrentsAndLoads)
{
  constexpr std::size_t kN = 2;
  {
    auto first = SharedMemoryChannel::create(name_, kN);
    ASSERT_TRUE(first.has_value());
    auto access = SharedMemoryChannel::Access(first.value());
    (*access).hw_currents()[1] = 4.2f;
    (*access).hw_loads()[1] = 0.7f;
  }
  // Release unlinks the name, so the restart gets a fresh, zeroed segment:
  // stale data from the previous run must not leak into the new one.
  auto second = SharedMemoryChannel::create(name_, kN);
  ASSERT_TRUE(second.has_value());
  auto access = SharedMemoryChannel::Access(second.value());
  EXPECT_EQ((*access).hw_currents()[1], 0.0);
  EXPECT_EQ((*access).hw_loads()[1], 0.0);
}

TEST_F(SharedMemoryChannelTest, SecondCreateWhileFirstIsAliveFails)
{
  constexpr std::size_t kN = 2;
  auto first = SharedMemoryChannel::create(name_, kN);
  ASSERT_TRUE(first.has_value());
  // Exclusive creation: a second creator on the same name must fail franchement
  // instead of re-zeroing the live segment (heartbeat included).
  auto second = SharedMemoryChannel::create(name_, kN);
  EXPECT_FALSE(second.has_value());
  // The live channel is untouched.
  auto access = SharedMemoryChannel::Access(first.value());
  (*access).hw_currents()[0] = 1.5f;
  ExternalMapping ext(name_, ActuatorSharedState::size_for(kN));
  ASSERT_TRUE(ext.ok());
  EXPECT_FLOAT_EQ(ext.read(raw_offset(kCurrents, kN, 0)), 1.5f);
}

TEST_F(SharedMemoryChannelTest, FirmwareWritesAreVisibleThroughCurrentsAndLoads)
{
  constexpr std::size_t kN = 3;
  auto channel = SharedMemoryChannel::create(name_, kN);
  ASSERT_TRUE(channel.has_value());

  ExternalMapping ext(name_, ActuatorSharedState::size_for(kN));
  ASSERT_TRUE(ext.ok());
  for (std::size_t i = 0; i < kN; ++i) {
    ext.write(raw_offset(kEfforts, kN, i), 10.0f + static_cast<float>(i));
    ext.write(raw_offset(kCurrents, kN, i), 0.25f * static_cast<float>(i + 1));
    ext.write(raw_offset(kLoads, kN, i), -0.5f * static_cast<float>(i + 1));
  }

  auto access = SharedMemoryChannel::Access(channel.value());
  for (std::size_t i = 0; i < kN; ++i) {
    EXPECT_FLOAT_EQ((*access).hw_efforts()[i], 10.0f + static_cast<float>(i));
    EXPECT_FLOAT_EQ((*access).hw_currents()[i], 0.25f * static_cast<float>(i + 1));
    EXPECT_FLOAT_EQ((*access).hw_loads()[i], -0.5f * static_cast<float>(i + 1));
  }
}

TEST_F(SharedMemoryChannelTest, AccessBumpsCommandSeqTwice)
{
  auto channel = SharedMemoryChannel::create(name_, 1);
  ASSERT_TRUE(channel.has_value());
  std::uint64_t before = 0;
  {
    auto access = SharedMemoryChannel::Access(channel.value());
    before = (*access).command_seq.load();
    // Odd while held (seqlock writer side).
    EXPECT_EQ(before % 2, 1u);
  }
  auto access = SharedMemoryChannel::Access(channel.value());
  EXPECT_EQ((*access).command_seq.load(), before + 2);
}

TEST_F(SharedMemoryChannelTest, BareNodeNameGetsLeadingSlash)
{
  const std::string bare = name_.substr(1);
  auto channel = SharedMemoryChannel::create(bare, 1);
  ASSERT_TRUE(channel.has_value());
  ExternalMapping ext(name_, ActuatorSharedState::size_for(1));
  EXPECT_TRUE(ext.ok());
}

/// Restores ROS_DOMAIN_ID on scope exit.
class DomainEnv
{
public:
  explicit DomainEnv(const char * value)
  {
    if (const char * old = std::getenv("ROS_DOMAIN_ID")) {
      saved_ = old;
    }
    if (value == nullptr) {
      unset_env_var("ROS_DOMAIN_ID");
    } else {
      set_env_var("ROS_DOMAIN_ID", value);
    }
  }
  ~DomainEnv()
  {
    if (saved_) {
      set_env_var("ROS_DOMAIN_ID", saved_->c_str());
    } else {
      unset_env_var("ROS_DOMAIN_ID");
    }
  }

private:
  std::optional<std::string> saved_;
};

// The firmware side builds the same name: modules/backends/hardware/common/host/src/shm.rs.
TEST(LucyShmName, CarriesTheRosDomain)
{
  {
    DomainEnv env("3");
    EXPECT_EQ(lucy_shm_name("so_arm"), "/so_arm.domain3");
    EXPECT_EQ(lucy_shm_name("/so_arm"), "/so_arm.domain3");
  }
  {
    DomainEnv env("07");
    EXPECT_EQ(lucy_shm_name("so_arm"), "/so_arm.domain7");
  }
}

TEST(LucyShmName, MissingOrInvalidDomainIsZero)
{
  for (const char * value : {static_cast<const char *>(nullptr), "", "abc", "3x", "-1"}) {
    DomainEnv env(value);
    EXPECT_EQ(lucy_shm_name("so_arm"), "/so_arm.domain0") << (value ? value : "(unset)");
  }
}

/// Restores LUCY_SHM on scope exit.
class ShmOverrideEnv
{
public:
  explicit ShmOverrideEnv(const char * value)
  {
    if (const char * old = std::getenv("LUCY_SHM")) {
      saved_ = old;
    }
    if (value == nullptr) {
      unset_env_var("LUCY_SHM");
    } else {
      set_env_var("LUCY_SHM", value);
    }
  }
  ~ShmOverrideEnv()
  {
    if (saved_) {
      set_env_var("LUCY_SHM", saved_->c_str());
    } else {
      unset_env_var("LUCY_SHM");
    }
  }

private:
  std::optional<std::string> saved_;
};

// The firmware side reads the same variable: modules/backends/hardware/common/host/src/shm.rs.
TEST(LucyShmName, ShmOverrideWinsOverTheDerivedName)
{
  {
    DomainEnv domain("3");
    ShmOverrideEnv shm_env("/so_arm.robot1");
    EXPECT_EQ(lucy_shm_name("so_arm"), "/so_arm.robot1");
    EXPECT_EQ(lucy_shm_name("other_node"), "/so_arm.robot1");
  }
  {
    DomainEnv domain("3");
    ShmOverrideEnv shm_env("so_arm.robot2");  // bare name gets the leading slash
    EXPECT_EQ(lucy_shm_name("so_arm"), "/so_arm.robot2");
  }
  {
    DomainEnv domain("3");
    ShmOverrideEnv shm_env("");  // empty means unset
    EXPECT_EQ(lucy_shm_name("so_arm"), "/so_arm.domain3");
  }
}

// The firmware side checks the same cases: shm.rs (windows_name_hashes_the_instance_dir).
TEST(LucyShmName, WindowsNameHashesTheInstanceDir)
{
  const std::string so1 = "C:\\Users\\lucy\\AppData\\Local\\Temp\\lucy\\so1\\shm";
  EXPECT_EQ(lucy_shm_windows_name("arm", so1), "/arm.dir7d2967aa71e510a5");
  EXPECT_EQ(lucy_shm_windows_name("/head", so1 + "\\"), "/head.dir7d2967aa71e510a5");
  EXPECT_EQ(
    lucy_shm_windows_name("arm", "C:\\Users\\lucy\\AppData\\Local\\Temp\\lucy\\so2\\shm"),
    "/arm.dir8fdf1f727c903cb4");
  EXPECT_EQ(
    lucy_shm_windows_name("arm", "/run/user/1000/lucy/so1/shm/"), "/arm.dir873b8c511223511e");
  // UTF-8 bytes: the hash must not sign-extend chars.
  EXPECT_EQ(
    lucy_shm_windows_name("arm", "C:\\Users\\Zo\xc3\xa9\\lucy\\so1\\shm"),
    "/arm.dir4799c8e6185e2351");
  // FNV-1a 64 reference values.
  EXPECT_EQ(lucy_shm_windows_name("arm", ""), "/arm.dircbf29ce484222325");
  EXPECT_EQ(lucy_shm_windows_name("arm", "a"), "/arm.diraf63dc4c8601ec8c");
}

/// Restores LUCY_SHM_DIR on scope exit.
class ShmDirEnv
{
public:
  explicit ShmDirEnv(const char * value)
  {
    if (const char * old = std::getenv("LUCY_SHM_DIR")) {
      saved_ = old;
    }
    if (value == nullptr) {
      unset_env_var("LUCY_SHM_DIR");
    } else {
      set_env_var("LUCY_SHM_DIR", value);
    }
  }
  ~ShmDirEnv()
  {
    if (saved_) {
      set_env_var("LUCY_SHM_DIR", saved_->c_str());
    } else {
      unset_env_var("LUCY_SHM_DIR");
    }
  }

private:
  std::optional<std::string> saved_;
};

// The firmware side checks the same case: shm.rs (empty_shm_dir_counts_as_unset).
TEST(LucyShmName, EmptyShmDirCountsAsUnset)
{
  DomainEnv domain("3");
  ShmOverrideEnv shm_env("/so_arm.robot1");
  ShmDirEnv empty("");
  EXPECT_EQ(lucy_shm_name("arm"), "/so_arm.robot1");
}

#ifdef _WIN32
// The firmware side checks the same case: shm.rs (shm_dir_gives_the_windows_name).
TEST(LucyShmName, ShmDirGivesTheWindowsName)
{
  DomainEnv domain("3");
  ShmOverrideEnv shm_env("/x");  // the directory wins over the override
  ShmDirEnv dir("C:\\run\\so1\\shm");
  EXPECT_EQ(lucy_shm_name("arm"), lucy_shm_windows_name("arm", "C:\\run\\so1\\shm"));
}
#endif  // _WIN32

#ifndef _WIN32
// The firmware side builds the same name: modules/backends/hardware/common/host/src/shm.rs.
TEST(LucyShmName, ShmDirGivesOneFilePerNode)
{
  DomainEnv domain("3");
  ShmOverrideEnv shm_env("/so_arm.robot1");  // the directory wins over the override
  ShmDirEnv dir("/run/so1/shm");
  EXPECT_EQ(lucy_shm_name("arm"), "/run/so1/shm/arm.shm");
  EXPECT_EQ(lucy_shm_name("/head"), "/run/so1/shm/head.shm");
  {
    ShmDirEnv trailing("/run/so1/shm/");
    EXPECT_EQ(lucy_shm_name("arm"), "/run/so1/shm/arm.shm");
  }
  {
    ShmDirEnv empty("");  // empty means unset: the override applies again
    EXPECT_EQ(lucy_shm_name("arm"), "/so_arm.robot1");
  }
}

TEST(SharedMemoryFile, NodesOfOneInstanceGetOwnSegmentsInsideTheDirectory)
{
  const std::filesystem::path dir =
    std::filesystem::temp_directory_path() / ("lucy_shm_" + std::to_string(getpid()));
  std::filesystem::remove_all(dir);
  {
    ShmDirEnv env(dir.c_str());
    const std::string arm = lucy_shm_name("arm");
    const std::string head = lucy_shm_name("head");

    auto first = SharedMemoryChannel::create(arm, 2);
    auto second = SharedMemoryChannel::create(head, 2);
    ASSERT_TRUE(first.has_value());
    ASSERT_TRUE(second.has_value()) << "two nodes must not share a segment";
    EXPECT_TRUE(std::filesystem::exists(dir / "arm.shm"));
    EXPECT_TRUE(std::filesystem::exists(dir / "head.shm"));
    EXPECT_TRUE(SharedMemorySegment::has_live_owner(arm));
    // A live creator keeps its own file: a second one for the same node is refused.
    EXPECT_FALSE(SharedMemoryChannel::create(arm, 2).has_value());
  }
  std::filesystem::remove_all(dir);
}

TEST(SharedMemoryFile, LeftoverIsRecoveredWhenItsOwnerPidWasGivenToAnotherProgram)
{
  const std::filesystem::path dir =
    std::filesystem::temp_directory_path() / ("lucy_shm_reused_pid_" + std::to_string(getpid()));
  std::filesystem::remove_all(dir);
  std::filesystem::create_directories(dir);
  {
    ShmDirEnv env(dir.c_str());
    const std::string arm = lucy_shm_name("arm");
    std::ofstream(arm).close();
    std::filesystem::resize_file(arm, ActuatorSharedState::size_for(2));
    std::ofstream(arm + ".owner") << getpid();

    EXPECT_FALSE(SharedMemorySegment::has_live_owner(arm));
    EXPECT_TRUE(SharedMemoryChannel::create(arm, 2).has_value());
  }
  std::filesystem::remove_all(dir);
}

// ---------------------------------------------------------------------------
// Crash leftover vs live owner (POSIX shm)
// ---------------------------------------------------------------------------

#include <atomic>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>

namespace
{
/// Raw segment that survives its creator object, standing in for a crashed process.
class CrashLeftover
{
public:
  CrashLeftover(const std::string & name, std::size_t size)
  : name_(name)
  {
    fd_ = shm_open(name.c_str(), O_CREAT | O_RDWR, 0600);
    EXPECT_NE(fd_, -1);
    EXPECT_EQ(ftruncate(fd_, static_cast<off_t>(size)), 0);
    addr_ = mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd_, 0);
    EXPECT_NE(addr_, MAP_FAILED);
  }
  ~CrashLeftover()
  {
    if (addr_ != nullptr && addr_ != MAP_FAILED) {
      munmap(addr_, ActuatorSharedState::size_for(kN_));
    }
    if (fd_ != -1) {
      close(fd_);
    }
    shm_unlink(name_.c_str());
  }
  ActuatorSharedState * state() {return static_cast<ActuatorSharedState *>(addr_);}
  static constexpr std::size_t kN_ = 2;

private:
  std::string name_;
  int fd_ = -1;
  void * addr_ = nullptr;
};
}  // namespace

TEST_F(SharedMemoryChannelTest, CrashLeftoverWithoutLivenessIsRecovered)
{
  constexpr std::size_t kN = CrashLeftover::kN_;
  const std::size_t size = ActuatorSharedState::size_for(kN);
  {
    // Simulate a crashed creator: the name exists, the header is dirty, and no
    // counter moves (no firmware, no control loop alive).
    CrashLeftover leftover(name_, size);
    leftover.state()->max_actuators = kN;
    leftover.state()->payload[0] = 9.9f;
    // Keep the name alive past the object: unlink in ~CrashLeftover is the cleanup.
    auto channel = SharedMemoryChannel::create(name_, kN);
    ASSERT_TRUE(channel.has_value()) << "stale leftover must be unlinked and recreated";
    auto access = SharedMemoryChannel::Access(channel.value());
    EXPECT_EQ((*access).hw_commands()[0], 0.0f);
    EXPECT_EQ((*access).heartbeat.load(), 0u);
  }
}

TEST_F(SharedMemoryChannelTest, LiveOwnerWithBeatingHeartbeatIsNotStolen)
{
  constexpr std::size_t kN = CrashLeftover::kN_;
  const std::size_t size = ActuatorSharedState::size_for(kN);
  CrashLeftover leftover(name_, size);
  std::atomic<bool> stop{false};
  std::thread heartbeat([&] {
      while (!stop.load()) {
        leftover.state()->heartbeat.fetch_add(1, std::memory_order_release);
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
      }
    });
  // A live firmware owns the segment: creation must fail, not reset it.
  auto channel = SharedMemoryChannel::create(name_, kN);
  EXPECT_FALSE(channel.has_value());
  stop.store(true);
  heartbeat.join();
}
#endif  // !_WIN32
