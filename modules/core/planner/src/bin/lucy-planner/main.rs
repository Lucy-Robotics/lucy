// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

mod arm;
mod planner;
mod server;

#[tokio::main]
async fn main() -> r2r::Result<()> {
    server::serve().await
}
