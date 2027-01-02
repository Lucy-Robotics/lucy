use host::usb_port::{Adapter, list_adapters};

#[test]
fn with_an_emulated_usb_no_real_port_is_ever_listed() {
    let dir = std::env::temp_dir().join(format!("lucy_emulated_usb_{}", std::process::id()));
    unsafe { std::env::set_var("LUCY_EMULATED_USB", &dir) };
    let adapters = || list_adapters(0x1a86, 0x55d3);
    assert_eq!(adapters(), []);

    std::fs::create_dir_all(&dir).unwrap();
    let port_name = dir.join("port").to_string_lossy().into_owned();
    std::fs::write(&port_name, "").unwrap();
    std::fs::write(format!("{port_name}.serial"), "SIMULATED-ARM").unwrap();
    assert_eq!(
        adapters(),
        [Adapter {
            port_name,
            serial: Some("SIMULATED-ARM".to_string()),
        }]
    );
    std::fs::remove_dir_all(&dir).unwrap();
}
