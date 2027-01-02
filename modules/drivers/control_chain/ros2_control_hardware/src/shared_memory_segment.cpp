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

#include <utility>

SharedMemorySegment::SharedMemorySegment(
  void * data, std::size_t size, void * handle, std::string name, bool created)
: data_(data), size_(size), handle_(handle), name_(std::move(name)), created_(created)
{
}

SharedMemorySegment::~SharedMemorySegment()
{
  // Only the exclusive creator unlinks: an opener (firmware side) must never
  // remove a name another process still owns. POSIX only; Windows has no unlink
  // for named mappings, so remove() is a no-op there.
  if (created_ && !name_.empty()) {
    remove(name_);
  }
  unmap();
}

SharedMemorySegment::SharedMemorySegment(SharedMemorySegment && other) noexcept
: data_(std::exchange(other.data_, nullptr)),
  size_(other.size_),
  handle_(std::exchange(other.handle_, nullptr)),
  name_(std::move(other.name_)),
  created_(std::exchange(other.created_, false)),
  owner_lock_fd_(std::exchange(other.owner_lock_fd_, -1))
{
}

SharedMemorySegment & SharedMemorySegment::operator=(SharedMemorySegment && other) noexcept
{
  if (this != &other) {
    if (created_ && !name_.empty()) {
      remove(name_);
    }
    unmap();
    data_ = std::exchange(other.data_, nullptr);
    size_ = other.size_;
    handle_ = std::exchange(other.handle_, nullptr);
    name_ = std::move(other.name_);
    created_ = std::exchange(other.created_, false);
    owner_lock_fd_ = std::exchange(other.owner_lock_fd_, -1);
  }
  return *this;
}
