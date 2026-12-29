use std::io;
use std::mem::{size_of, zeroed};

use tokio::process::{Child, Command};
use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
use windows_sys::Win32::System::Console::{GenerateConsoleCtrlEvent, CTRL_BREAK_EVENT};
use windows_sys::Win32::System::JobObjects::{
    AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
    SetInformationJobObject, TerminateJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
};
use windows_sys::Win32::System::Threading::CREATE_NEW_PROCESS_GROUP;

pub struct Group {
    job: HANDLE,
    pid: u32,
}

unsafe impl Send for Group {}
unsafe impl Sync for Group {}

impl Group {
    pub fn configure(command: &mut Command) {
        command.creation_flags(CREATE_NEW_PROCESS_GROUP);
    }

    pub fn attach(child: &Child) -> io::Result<Group> {
        let pid = child
            .id()
            .ok_or_else(|| io::Error::other("the child exited before it was grouped"))?;
        let process = child
            .raw_handle()
            .ok_or_else(|| io::Error::other("the child has no process handle"))?;
        unsafe {
            let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
            if job.is_null() {
                return Err(io::Error::last_os_error());
            }
            let group = Group { job, pid };
            let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = zeroed();
            limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            let configured = SetInformationJobObject(
                job,
                JobObjectExtendedLimitInformation,
                &limits as *const _ as *const _,
                size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
            );
            if configured == 0 || AssignProcessToJobObject(job, process as HANDLE) == 0 {
                return Err(io::Error::last_os_error());
            }
            Ok(group)
        }
    }

    pub fn terminate(&self) {
        if unsafe { GenerateConsoleCtrlEvent(CTRL_BREAK_EVENT, self.pid) } == 0 {
            tracing::warn!(
                "cannot send CTRL_BREAK to process {}: {}",
                self.pid,
                io::Error::last_os_error()
            );
        }
    }

    pub fn kill(&self) {
        unsafe {
            TerminateJobObject(self.job, 1);
        }
    }
}

impl Drop for Group {
    fn drop(&mut self) {
        unsafe {
            CloseHandle(self.job);
        }
    }
}
