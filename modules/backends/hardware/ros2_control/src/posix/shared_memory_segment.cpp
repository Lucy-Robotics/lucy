// Copyright 2026 Lucy Robotics Team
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

#include "shared_memory_segment.hpp"

#include <cerrno>
#include <charconv>
#include <fcntl.h>
#include <signal.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace
{
/// Sidecar shm object holding the creator pid, so a crash leftover (dead pid) can be
/// told from a live owner. Best effort: on filesystems with a short shm name limit
/// (macOS caps names at 31 chars) creation may fail and liveness then relies on the
/// caller's heartbeat probe alone.
std::string owner_name(const std::string & name)
{
  return name + ".owner";
}

bool write_owner(const std::string & name)
{
  const std::string owner = owner_name(name);
  shm_unlink(owner.c_str());  // stale sidecar of a dead creator; we hold the shm exclusively
  const int fd = shm_open(owner.c_str(), O_CREAT | O_EXCL | O_RDWR, 0600);
  if (fd == -1) {
    return false;
  }
  const std::string pid = std::to_string(static_cast<long>(getpid()));
  const bool ok = write(fd, pid.data(), pid.size()) == static_cast<ssize_t>(pid.size());
  close(fd);
  return ok;
}

bool pid_alive(long pid)
{
  if (pid <= 0) {
    return false;
  }
  if (kill(pid, 0) == 0 || errno == EPERM) {
    return true;  // exists (EPERM: exists but not ours)
  }
  return false;  // ESRCH: dead
}
}  // namespace

std::optional<SharedMemorySegment> SharedMemorySegment::create(
  const std::string & name, std::size_t size)
{
  // O_EXCL: a second creator must fail instead of re-zeroing a live segment.
  // The shm_unlink calls below only run after a successful exclusive create,
  // so they can never delete a name owned by another process.
  int fd = shm_open(name.c_str(), O_CREAT | O_EXCL | O_RDWR, 0600);
  if (fd == -1) {
    return std::nullopt;
  }

  struct stat st {};
  if (fstat(fd, &st) == -1 || ftruncate(fd, static_cast<off_t>(size)) == -1) {
    close(fd);
    shm_unlink(name.c_str());
    return std::nullopt;
  }

  void * addr = mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
  close(fd);
  if (addr == MAP_FAILED) {
    shm_unlink(name.c_str());
    return std::nullopt;
  }
  write_owner(name);
  return SharedMemorySegment(addr, size, nullptr, name, true);
}

std::optional<SharedMemorySegment> SharedMemorySegment::open(
  const std::string & name, std::size_t size)
{
  const int fd = shm_open(name.c_str(), O_RDWR, 0);
  if (fd == -1) {
    return std::nullopt;
  }
  void * addr = mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
  close(fd);
  if (addr == MAP_FAILED) {
    return std::nullopt;
  }
  return SharedMemorySegment(addr, size, nullptr, name, false);
}

void SharedMemorySegment::remove(const std::string & name)
{
  shm_unlink(name.c_str());
  shm_unlink(owner_name(name).c_str());
}

bool SharedMemorySegment::exists(const std::string & name)
{
  const int fd = shm_open(name.c_str(), O_RDWR, 0);
  if (fd == -1) {
    return false;
  }
  close(fd);
  return true;
}

bool SharedMemorySegment::has_live_owner(const std::string & name)
{
  const std::string owner = owner_name(name);
  const int fd = shm_open(owner.c_str(), O_RDWR, 0);
  if (fd == -1) {
    return false;
  }
  char text[32] {};
  const ssize_t n = read(fd, text, sizeof(text) - 1);
  close(fd);
  if (n <= 0) {
    return false;
  }
  long pid = 0;
  const auto [end, error] = std::from_chars(text, text + n, pid);
  if (error != std::errc() || end != text + n) {
    return false;
  }
  return pid_alive(pid);
}

void SharedMemorySegment::unmap()
{
  if (data_ != nullptr) {
    munmap(data_, size_);
    data_ = nullptr;
  }
}
