# Garmin Connect

AdventureLog can bring your activities in from Garmin Connect by itself: it downloads the file your watch recorded and logs it the same way as an import by hand.

It uses Garmin's Personal API, which reads your own account only. It cannot send anything to Garmin or to your watch.

## Connect

1. Open [Garmin Connect](https://connect.garmin.com/app/settings/personalApiToken) on the web: **Settings → Personal API Key**. Create a key and copy it; it is shown once.
2. In AdventureLog, go to **Settings → Integrations → Garmin Connect**, paste the key, and choose from which day on and which kinds of activities you want.

New activities then come every hour, or at once with **Sync now**. Choose an earlier day later to get older activities too.

## Good to know

- An activity you already have is not added again, and one you delete here does not come back.
- Recordings without GPS are left out and listed with the reason. Add their file by hand to choose the place.
- The name and the sport are those from Garmin Connect.
- A key lasts a year at most. Garmin writes to you before it expires. Put the new one in with **Edit**.
- The server needs to reach `personal.connectapi.garmin.com`, and the background worker has to run (it does by default).
