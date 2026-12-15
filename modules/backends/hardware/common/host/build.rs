fn main() {
    println!("cargo::rustc-check-cfg=cfg(android_bridge)");
    println!("cargo::rerun-if-env-changed=ANDROID_ROOT");
    if std::env::var_os("ANDROID_ROOT").is_some() {
        println!("cargo::rustc-cfg=android_bridge");
    }
}
