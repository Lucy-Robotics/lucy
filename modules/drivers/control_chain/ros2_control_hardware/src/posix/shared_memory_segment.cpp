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

#include "shared_memory_segment.hpp"

#include <cerrno>
#include <charconv>
#include <fcntl.h>
#include <filesystem>
#include <signal.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace
{
/// A name with a '/' past its first character is a file path (the segment lives in
/// the instance's runtime directory), anything else is a POSIX shm name.
bool is_file_path(const std::string & name)
{
  return name.size() > 1 && name.find('/', 1) != std::string::npos;
}

int open_segment(const std::string & name, int flags, mode_t mode)
{
  return is_file_path(name) ? ::open(name.c_str(), flags | O_CLOEXEC, mode) :
         shm_open(name.c_str(), flags, mode);
}

void unlink_segment(const std::string & name)
{
  if (is_file_path(name)) {
    ::unlink(name.c_str());
  } else {
    shm_unlink(name.c_str());
  }
}

/// Sidecar locked by the creator for its whole life, so a crash leftover (free lock) can
/// be told from a live owner. It also holds the creator pid, for the systems that cannot
/// lock a shm object (macOS). Best effort: on filesystems with a short shm name limit
/// (macOS caps names at 31 chars) creation may fail and liveness then relies on the
/// caller's heartbeat probe alone.
std::string owner_name(const std::string & name)
{
  return name + ".owner";
}

int lock_owner(const std::string & name)
{
  const std::string owner = owner_name(name);
  unlink_segment(owner);  // stale sidecar of a dead creator; we hold the shm exclusively
  const int fd = open_segment(owner, O_CREAT | O_EXCL | O_RDWR, 0600);
  if (fd == -1) {
    return -1;
  }
  flock(fd, LOCK_EX);
  const std::string pid = std::to_string(static_cast<long>(getpid()));
  if (write(fd, pid.data(), pid.size()) != static_cast<ssize_t>(pid.size())) {
    close(fd);
    return -1;
  }
  return fd;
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
  if (is_file_path(name)) {
    std::error_code ignored;  // a missing directory shows as the open failing below
    std::filesystem::create_directories(std::filesystem::path(name).parent_path(), ignored);
  }
  int fd = open_segment(name, O_CREAT | O_EXCL | O_RDWR, 0600);
  if (fd == -1) {
    return std::nullopt;
  }

  struct stat st {};
  if (fstat(fd, &st) == -1 || ftruncate(fd, static_cast<off_t>(size)) == -1) {
    close(fd);
    unlink_segment(name);
    return std::nullopt;
  }

  void * addr = mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
  close(fd);
  if (addr == MAP_FAILED) {
    unlink_segment(name);
    return std::nullopt;
  }
  SharedMemorySegment segment(addr, size, nullptr, name, true);
  segment.owner_lock_fd_ = lock_owner(name);
  return segment;
}

std::optional<SharedMemorySegment> SharedMemorySegment::open(
  const std::string & name, std::size_t size)
{
  const int fd = open_segment(name, O_RDWR, 0);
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
  unlink_segment(name);
  unlink_segment(owner_name(name));
}

bool SharedMemorySegment::exists(const std::string & name)
{
  const int fd = open_segment(name, O_RDWR, 0);
  if (fd == -1) {
    return false;
  }
  close(fd);
  return true;
}

bool SharedMemorySegment::has_live_owner(const std::string & name)
{
  const std::string owner = owner_name(name);
  const int fd = open_segment(owner, O_RDWR, 0);
  if (fd == -1) {
    return false;
  }
  if (flock(fd, LOCK_SH | LOCK_NB) == 0) {
    close(fd);
    return false;
  }
  if (errno == EWOULDBLOCK) {
    close(fd);
    return true;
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
  if (owner_lock_fd_ != -1) {
    close(owner_lock_fd_);
    owner_lock_fd_ = -1;
  }
}
