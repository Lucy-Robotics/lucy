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

#ifndef LUCY_ROS2_CONTROL_HARDWARE__SHARED_MEMORY_SEGMENT_HPP_
#define LUCY_ROS2_CONTROL_HARDWARE__SHARED_MEMORY_SEGMENT_HPP_

#include <cstddef>
#include <optional>
#include <string>

class SharedMemorySegment
{
public:
  /// Exclusive creation: fails if ``name`` already exists (a second creator must not
  /// reset a live segment). On success the segment unlinks ``name`` on destruction.
  static std::optional<SharedMemorySegment> create(const std::string & name, std::size_t size);
  static std::optional<SharedMemorySegment> open(const std::string & name, std::size_t size);
  static void remove(const std::string & name);
  /// True when ``name`` currently exists. Used to tell a live segment from a crash leftover.
  static bool exists(const std::string & name);
  /// True when a live process owns ``name``. POSIX: the creator keeps an owner sidecar
  /// (``<name>.owner``) locked, and the kernel drops the lock when it dies.
  /// Windows has no sidecar: always false (crash recovery is manual there).
  static bool has_live_owner(const std::string & name);

  ~SharedMemorySegment();
  SharedMemorySegment(const SharedMemorySegment &) = delete;
  SharedMemorySegment & operator=(const SharedMemorySegment &) = delete;
  SharedMemorySegment(SharedMemorySegment && other) noexcept;
  SharedMemorySegment & operator=(SharedMemorySegment && other) noexcept;

  void * data() const {return data_;}

private:
  SharedMemorySegment(void * data, std::size_t size, void * handle, std::string name, bool created);
  void unmap();

  void * data_ = nullptr;
  std::size_t size_ = 0;
  void * handle_ = nullptr;
  std::string name_;
  bool created_ = false;
  int owner_lock_fd_ = -1;
};

#endif  // LUCY_ROS2_CONTROL_HARDWARE__SHARED_MEMORY_SEGMENT_HPP_
