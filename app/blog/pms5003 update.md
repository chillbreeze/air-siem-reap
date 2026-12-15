title: Update: SEN55 vs. PMS5003 + BME280 Test Results
date: 2026-12-15
summary: After running both sensors side by side for a few days, I found the SEN55 reads about 2 to 2.5 °C too warm at night, which also throws off its humidity.

## Three Days of Sensor Testing

For the past three days, I ran two setups side by side: the SEN55, and a PMS5003 paired with a BME280. The results point to a problem with the SEN55's temperature readings.

The SEN55 has its temperature/humidity sensor in the same housing as its PM2.5 sensor. I think heat from the electronics, along with warmth held in the case, is keeping that sensor warmer than the outside air at night. That throws off the humidity too, because a sensor that's warmer than the surrounding air reports a lower relative humidity.

Overnight, the SEN55 read about 2 to 2.5 °C warmer than the BME280, and its humidity was about 10 to 13 percentage points lower. Around midday, the two nearly matched.

![temperature comparison](temperature-2026-12-15%2012-43-48.png)

![humidity comparison](humidity-2026-12-15%2012-43-58.png)

I had suspected this for a while. It was just a matter of putting in the effort to run a small experiment and find out.

### New Sensors

I've ordered replacements, which should arrive in a week or two:

- **Sensirion SPS30:** a standalone particulate sensor with no built-in temperature/humidity sensor.
- **Sensirion SHT45:** a dedicated temperature/humidity sensor. It will sit apart from the PM2.5 sensor, exposed to the outside air through a hole in the case.

Separating the two should give me more accurate readings, closer to what the BME280 is showing now. Both sensors will be driven by a Seeed Studio XIAO ESP32C3 with an external 2.4 GHz WiFi antenna.

Once everything arrives and is wired up, I'll run another round of comparison tests and post the results here.