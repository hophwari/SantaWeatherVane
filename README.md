# SantaWeatherVane
Santa predicts the wind.

Usage:  
  python3 main.py --lat 66.5436 --lon 25.8443 \
  --windlimit 24 --bridge 192.168.0.1 \
  --user YOUR_HUE_USERNAME --lightname Santa

Arguments:
* lat latitude e.g. 66.5436
* lon longitude e.g. 25.8443
* bridge - hue bridge ip e.g.  192.168.0.1
* user abc123YourLongKeyHere
* lightname  e.g. Santa
* windlimit e.g 24  kph

For local configuration, copy `.env.example` to `.env` and replace the example
values. The `.env` file is ignored by Git and should not be committed. When
`.env` is present, its values are used as defaults; command-line arguments
override those values.

## Web dashboard

When the program is running, open [http://localhost:5004](http://localhost:5004)
to see the festive live dashboard. It displays current weather and conditions,
next-hour wind and gusts, the Santa Hue light status, and whether the current time
is within an active schedule window. The page refreshes every minute; readings update
when the weather and switch polling loop runs (every 10 minutes). The server
listens on port `5004` on all network interfaces.


Hue Bridge Discovery:

1. Find your bridge's IP address

Check your router's connected devices list, or
Open https://discovery.meethue.com in a browser, which returns JSON containing your bridge's internalipaddress.

2. Press the link button, then send the request
Press the large round button on top of the bridge, then within about 30 seconds send this (replace the IP):

bash
curl -k -X POST https://192.168.1.x/api \
  -H "Content-Type: application/json" \
  -d '{"devicetype":"my_app#my_device","generateclientkey":true}'

The -k flag is needed because the bridge uses a self-signed certificate. Older guides use plain http://, which is being phased out, so prefer HTTPS.

3. Read the response
If you pressed the button in time, you'll get something like:

json
[{"success":{"username":"abc123YourLongKeyHere","clientkey":"..."}}]

That username is your authorized key. If you didn't press the button in time, you'll get "link button not pressed". Just press it and run the command again.

4. Use it

API v1: https://<bridge-ip>/api/<username>/lights
API v2: https://<bridge-ip>/clip/v2/resource/light with the header hue-application-key: <username>
