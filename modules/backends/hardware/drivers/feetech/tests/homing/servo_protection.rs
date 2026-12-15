use feetech::feetech::ServoProtection;

use crate::fake_bus::FakeBus;
use crate::fixtures::driver;
use crate::fixtures::no_delay;

const GRIPPER: ServoProtection = ServoProtection {
    max_torque: 500,
    protection_current: 250,
    overload_torque: 25,
};

#[test]
fn gripper_protection_reaches_only_that_servo_and_leaves_the_eeprom_locked() {
    let mut bus = FakeBus::with_positions(&[(1, 2048), (2, 2048)]);

    driver()
        .set_servo_protection(&mut bus, 2, GRIPPER, &mut no_delay())
        .unwrap();

    let gripper = bus.servo(2);
    assert_eq!(gripper.max_torque, 500);
    assert_eq!(gripper.torque_limit, 500);
    assert_eq!(gripper.protection_current, 250);
    assert_eq!(gripper.overload_torque, 25);
    assert!(gripper.locked);

    let arm = bus.servo(1);
    assert_eq!((arm.max_torque, arm.torque_limit), (1000, 1000));
    assert_eq!((arm.protection_current, arm.overload_torque), (500, 80));
    assert!(arm.locked);
}
