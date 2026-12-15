title: Is the SEN55 Sensor Accurate in Humid Weather?
date: 2026-12-13
summary: Testing whether the Sensirion SEN55's built-in temperature and humidity readings hold up outdoors, using a PMS5003 and a BME280 for comparison.

## Why I did this

While browsing forum.sensor.community, I came across a debate about whether the Sensirion SEN55 is a good choice for outdoor monitoring. The concern is that the SEN55 puts its PM2.5, temperature, and humidity sensors in one housing, so heat from the unit's own electronics pushes the temperature reading slightly high. Sensirion corrects for this with its own algorithm. Critics argue the correction drifts once humidity climbs above about 80%. Humidity affects how optical sensors count particles, so a bad humidity reading can make the PM2.5 numbers less accurate too.

I wanted to see if that held up with my own setup.

## The experiment

I ran a Plantower PMS5003 PM2.5 sensor and a separate BME280 temperature/humidity sensor next to my SEN55 for 24 hours, then compared the data in Grafana.

![pms5003-sen55-2026-12-13](pms5003-sen55-2026-12-13.jpg)

### PM2.5

For most of the day, the two PM2.5 sensors tracked each other closely. The exceptions were two large spikes when my neighbor fired up their barbecue and the smoke drifted over. The SEN55 peaked at about 1,137 µg/m³, while the PMS5003 topped out around 614 µg/m³.

Part of that gap probably comes down to the specs. Plantower rates the PMS5003's effective range at 0–500 µg/m³, while Sensirion rates the SEN55 up to 1,000 µg/m³. Once the smoke pushed past 500, the PMS5003 was working outside the range where its readings can be trusted. You can also see the PMS5003 react a minute or two later than the SEN55 on both spikes.

![aqi-corrected-2026-12-13 15-02-23](aqi-corrected-2026-12-13%2015-02-23.png)

### Temperature and humidity

Overnight, the SEN55 read about 2 °C warmer than the BME280 (roughly 30 °C vs. 28 °C). Relative humidity depends on temperature: warmer air can hold more moisture, so the same amount of water vapor shows up as a lower percentage. As a result, the SEN55 also reported lower humidity, around 75% compared to the BME280's 88–90%.

That's the interesting part. The BME280 shows humidity sitting near 90% all night, right in the range the forum post warned about, while the SEN55 never reported more than 77%. If the SEN55's PM2.5 compensation relies on its own humidity reading, it was working with numbers about 13 points too low.

After sunrise, the gap closed. Humidity dropped sharply around 08:00, and by late morning the two sensors were within about half a degree and a few percent of each other.

The SEN55's temperature line is also noticeably smoother than the BME280's. The BME280 picks up the small, quick swings in the outdoor air, while the SEN55 barely moves from minute to minute. That suggests it's reporting a filtered, compensated value rather than the actual air temperature.

![temperature-2026-12-13 15-06-29](temperature-2026-12-13%2015-06-29.png)

![humidity-2026-12-13 15-06-21](humidity-2026-12-13%2015-06-21.png)

## Conclusion
After 24 hours, I think the forum argument holds up, at least partly. For PM2.5 the SEN55 did well: it tracked the PMS5003 closely most of the day and handled the barbecue smoke better because of its wider measurement range. Its built-in temperature and humidity readings are a different story. Overnight it read about 2 °C warm and around 13 points low on humidity, and that happened at exactly the high humidity where its compensation is supposed to matter most.

So I'm not convinced the SEN55 is a bad outdoor sensor, but I wouldn't trust its onboard temperature and humidity on their own. Pairing it with a separate sensor like the BME280 gives a much more realistic picture of outdoor conditions. One day of data isn't enough to settle the question. Next I want to run the comparison longer, through more humid nights, to see whether the gap stays consistent and how much it actually affects the PM2.5 readings.