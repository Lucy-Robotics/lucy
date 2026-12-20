use crate::servo2040::config;
use crate::servo2040::pwm_outputs::{CLOCK_DIVIDER, PERIOD_TICKS, PwmOutputs};
use crate::servo2040::sensors::SensorBank;
use crate::ws2812::QWs2812;
use core::option::Option;

use pca9685::Pca9685;
use pca9685::cached::CachedPca;
use rp2040_hal::adc::{Adc, AdcPin};
use rp2040_hal::fugit::RateExtU32;
use rp2040_hal::pio::PIOExt;
use rp2040_hal::{Clock, I2C, Sio, Timer, Watchdog, clocks, gpio, pac, pio, pwm, usb};

pub type I2cBus = I2C<
    pac::I2C0,
    (
        gpio::Pin<gpio::bank0::Gpio20, gpio::FunctionI2C, gpio::PullUp>,
        gpio::Pin<gpio::bank0::Gpio21, gpio::FunctionI2C, gpio::PullUp>,
    ),
>;

const SERVO2040_SDA: u8 = 20;
const SERVO2040_SCL: u8 = 21;
const I2C_HZ: u32 = 400_000;

const _: () = assert!(
    config::I2C_SDA == SERVO2040_SDA && config::I2C_SCL == SERVO2040_SCL,
    "this firmware only drives the Servo2040 I2C pins, GPIO 20 and 21"
);
const _: () = assert!(
    config::PCA_BUSES.len() <= 1,
    "this firmware drives at most one PCA9685 per board"
);

pub struct Resources {
    pub watchdog: Watchdog,
    pub usb_bus: Option<usb::UsbBus>,
    pub timer: Timer,
    pub delay: cortex_m::delay::Delay,
    pub ws: Option<
        QWs2812<
            pac::PIO0,
            pio::SM0,
            gpio::Pin<gpio::bank0::Gpio18, gpio::FunctionPio0, gpio::PullDown>,
            6,
        >,
    >,
    pub outputs: PwmOutputs,
    pub pca: Option<CachedPca<I2cBus>>,
    pub sensors: SensorBank,
}

macro_rules! start_slice {
    ($slices:expr, $pins:expr, $slice:ident, $a:ident, $b:ident) => {{
        let mut slice = $slices.$slice;
        slice.set_div_int(CLOCK_DIVIDER);
        slice.set_top(PERIOD_TICKS - 1);
        slice
            .channel_a
            .output_to($pins.$a.into_function::<gpio::FunctionPwm>());
        slice
            .channel_b
            .output_to($pins.$b.into_function::<gpio::FunctionPwm>());
        slice.enable();
        slice
    }};
}

pub fn init() -> Resources {
    let core = cortex_m::Peripherals::take().unwrap();
    let mut pac = pac::Peripherals::take().unwrap();

    let mut watchdog = Watchdog::new(pac.WATCHDOG);
    let sio = Sio::new(pac.SIO);
    let pins = gpio::Pins::new(
        pac.IO_BANK0,
        pac.PADS_BANK0,
        sio.gpio_bank0,
        &mut pac.RESETS,
    );
    let (mut pio, sm0, _, _, _) = pac.PIO0.split(&mut pac.RESETS);

    let clocks = clocks::init_clocks_and_plls(
        12_000_000,
        pac.XOSC,
        pac.CLOCKS,
        pac.PLL_SYS,
        pac.PLL_USB,
        &mut pac.RESETS,
        &mut watchdog,
    )
    .ok()
    .unwrap();
    let timer = Timer::new(pac.TIMER, &mut pac.RESETS, &clocks);
    let delay = cortex_m::delay::Delay::new(core.SYST, clocks.system_clock.freq().to_Hz());

    let ws2812 = QWs2812::new(
        pins.gpio18.into_function(),
        &mut pio,
        sm0,
        clocks.peripheral_clock.freq(),
        timer.count_down(),
    );

    let usb_bus = usb::UsbBus::new(
        pac.USBCTRL_REGS,
        pac.USBCTRL_DPRAM,
        clocks.usb_clock,
        true,
        &mut pac.RESETS,
    );

    let slices = pwm::Slices::new(pac.PWM, &mut pac.RESETS);
    let outputs = PwmOutputs {
        s0: start_slice!(slices, pins, pwm0, gpio0, gpio1),
        s1: start_slice!(slices, pins, pwm1, gpio2, gpio3),
        s2: start_slice!(slices, pins, pwm2, gpio4, gpio5),
        s3: start_slice!(slices, pins, pwm3, gpio6, gpio7),
        s4: start_slice!(slices, pins, pwm4, gpio8, gpio9),
        s5: start_slice!(slices, pins, pwm5, gpio10, gpio11),
        s6: start_slice!(slices, pins, pwm6, gpio12, gpio13),
        s7: start_slice!(slices, pins, pwm7, gpio14, gpio15),
    };

    let i2c = I2C::new_controller(
        pac.I2C0,
        pins.gpio20.reconfigure(),
        pins.gpio21.reconfigure(),
        I2C_HZ.Hz(),
        &mut pac.RESETS,
        clocks.system_clock.freq(),
    );
    let pca = config::PCA_BUSES
        .first()
        .map(|bus| CachedPca::new(Pca9685::new(i2c, bus.address), u32::from(bus.frequency_hz)));

    let mut adc = Adc::new(pac.ADC, &mut pac.RESETS);
    let core_temperature = adc.take_temp_sensor().unwrap();
    let shared = AdcPin::new(pins.gpio29.into_floating_input()).unwrap();
    let sensors = SensorBank::new(
        adc,
        shared,
        core_temperature,
        (
            pins.gpio22.into_push_pull_output(),
            pins.gpio24.into_push_pull_output(),
            pins.gpio25.into_push_pull_output(),
        ),
    );

    Resources {
        watchdog,
        usb_bus: Some(usb_bus),
        ws: Some(ws2812),
        timer,
        delay,
        outputs,
        pca,
        sensors,
    }
}
