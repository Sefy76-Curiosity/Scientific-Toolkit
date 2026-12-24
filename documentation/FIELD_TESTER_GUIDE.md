# Field tester guide

Thank you for testing. The Toolkit's phone page and its Hardware section were built **without access to real field devices**, so your reports are what turns "should work" into "works".

You do not need to be a programmer. Report what you did, what you expected and what happened, even when everything worked.

## What you need

- Scientific Toolkit running on a computer (see [INSTALLATION.md](INSTALLATION.md)), with **Server Mode** enabled ([SERVER_MODE_GUIDE.md](SERVER_MODE_GUIDE.md)).
- An Android phone with **Chrome** (iPhones cannot use most hardware routes).
- Optional: any device from [HARDWARE_PHONE_GUIDE.md](HARDWARE_PHONE_GUIDE.md).

## Test 1 - Collect with no signal (about 10 minutes)

1. Start the server with the free tunnel, open the address on the phone, sign in, and leave it open for a minute (this saves the page for offline use).
2. Optionally *Install this app*.
3. Switch the phone to **airplane mode**.
4. Open the app. Add three records (one with GPS, one with a photo, one with an attached file).
5. Switch airplane mode off, press **Send to the Toolkit**.
6. On the computer check the three records arrived once each, with their photos and files.

Report: phone model, Android and Chrome versions, what happened at each step.

## Test 2 - A hardware device

1. Open **Add data > Hardware**, choose your device's field and device.
2. Follow the card's setup steps.
3. Record: Did it connect? Did a reading arrive? Was the number correct against the device's own display? Did the value land in the field you chose?

Please report even if the browser said the feature is not available - that is useful too (include the message).

## Test 3 - Analysis (only if you have excavation or zooarchaeology records; about 5 minutes)

1. In the Toolkit, load a table made from locus cards or context sheets (or the made-up `samples/excavation_test.csv` first, to see what to expect).
2. On the phone, signed in and online: **Add data > Analysis**, open a field, then choose a plugin.
3. In the Excavation Analysis Suite open **Harris matrix**, **Recording checks** and **Loci register**; in the Zooarchaeology Suite try **Cross-tabulation and test** and **Locus summary**. Compare them with the plugin windows on the computer.
4. Report anything that differs, any tool that is greyed out when it should work, and whether the picture is readable on your screen.

## How to report

Open an issue:

- GitHub: <https://github.com/Sefy76-Curiosity/Scientific-Toolkit/issues/new/choose> (choose *Hardware test report* or *Bug report*)
- GitLab: <https://gitlab.com/sefy76/scientific-toolkit/-/issues/new> (choose the *Hardware_test* or *Bug* template)

Include: device (maker and exact model), phone model, Android version, Chrome version, the address type (tunnel https or LAN http), and a screenshot if something looked wrong. **Never post your password, tunnel address token or any key.**
