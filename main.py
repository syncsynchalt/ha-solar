import framebuf
import machine
import utime
import network
import requests
import random
import images
import secrets
from display import EPD_2in13_V4
from network import STAT_IDLE, STAT_CONNECTING, STAT_WRONG_PASSWORD, \
                    STAT_NO_AP_FOUND, STAT_CONNECT_FAIL, STAT_GOT_IP


### globals ###
epd = EPD_2in13_V4(landscape=True)
wlan = network.WLAN(network.STA_IF)


def draw_image(imgdata: list[int], x, y, w, h):
    fb = framebuf.FrameBuffer(bytearray(imgdata), w, h, framebuf.MONO_HLSB)
    epd.blit(fb, x, y)


def show_display():
    epd.flip()
    epd.display(epd.buffer)


def display_line(text: str):
    print('Display: %s' % text)

    xoff = 5
    yoff = 20
    size = 3
    twid = 10  # (250px - 10px) / size*8

    epd.fill(0xff)
    while text:
        epd.large_text(text[0:twid], xoff, yoff, size, 0x00)
        text = text[twid:]
        yoff += (size * 8)
    show_display()


def wifi_status(s: int) -> str:
    ''' Human-readable wifi status '''
    if s == STAT_IDLE:
        return "idle"
    if s == STAT_CONNECTING:
        return "connecting"
    if s == STAT_WRONG_PASSWORD:
        return "badpass"
    if s == STAT_NO_AP_FOUND:
        return "no ap"
    if s == STAT_CONNECT_FAIL:
        return "connfail"
    if s == STAT_GOT_IP:
        return "success"
    return str(s)


def connect() -> str:
    ssid = secrets.wifi_ssid
    password = secrets.wifi_pass
    if wlan.isconnected():
        return wlan.ifconfig()[0]

    last_activation = 0
    last_status = None
    while not wlan.isconnected():
        if wlan.status() != last_status:
            last_status = wlan.status()
            display_line("Wifi: %s" % wifi_status(wlan.status()))
        if last_activation < utime.time() - 60:
            wlan.active(False)
            utime.sleep(1)
            wlan.active(True)
            wlan.connect(ssid, password)
            last_activation = utime.time()
        utime.sleep(1)

    try:
        url = 'http://crafty.local:8080/alive.txt'
        print('Trying HTTP request to %s' % url)
        requests.get(url, timeout=0.5)
    except Exception as e:
        pass

    ip = wlan.ifconfig()[0]
    display_line(ip)
    return ip


def get_sensor_state(sensor: str) -> str:
    tok = secrets.auth_tok
    req = requests.get('http://homeassistant.local/api/states/%s' % sensor,
                        headers = {
                            'Content-Type': 'application/json',
                            'Authorization': 'Bearer %s' % tok
                        })
    data = req.json()
    return data['state']


def get_solar_power() -> float:
    state = get_sensor_state('sensor.solar_power')
    print('solar: %d' % float(state))
    return float(state)


def sun_above_horizon() -> bool:
    return get_sensor_state('sun.sun') == 'above_horizon'


def show_power(power: int):
    try:
        epd.fill(0xff)
        draw_image(images.sun, 0, 18, images.sun_w, images.sun_h)

        left_margin = 110
        top = 25
        left = left_margin
        for digit in list(str(power)):
            draw_image(images.digits[int(digit)], left, top, images.digits_w, images.digits_h)
            left += images.digits_w

        top += images.digits_h
        left = left_margin
        draw_image(images.watts, left + 3, top, images.watts_w, images.watts_h)

        show_display()
    except Exception as e:
        print("Exception", e)
        display_line("Err: %s" % str(e))


def show_night():
    epd.fill(0xff)
    left = 0 + random.randint(0, 153)
    draw_image(images.moon, left, 18, images.moon_w, images.moon_h)
    show_display()


if __name__=='__main__':

    network.hostname('solar-display')
    epd.init()
    display_line("Init")
    night_display = False
    err_count = 0

    while True:
        try:
            if not night_display:
                epd.init()
            connect()
            if sun_above_horizon():
                if night_display:
                    epd.init()
                    night_display = False
                power = int(get_solar_power())
                show_power(power)

            else:
                if not night_display:
                    night_display = True
                    show_night()

            err_count = 0

        except Exception as e:
            print("Exception", e)
            display_line("Err: %s" % str(e))
            err_count += 1
            if err_count > 10:
                machine.reset()

        epd.sleep()
        utime.sleep(300)
