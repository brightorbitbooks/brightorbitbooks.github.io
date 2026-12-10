# Turn on visit counting for the website (about 5 minutes)

Written 2026-12-09 by Signal Tower.

**Why:** today the website counts no visits at all. Gumroad shows views of its own product pages and Search Console shows Google searches, but nothing shows how many people open our site or which pages send them to Gumroad. The counter is already built into the site and switched off. It turns on with one command once you have a GoatCounter account.

**What GoatCounter is:** a small visit counter. No cookies, so no cookie banner. It does not store IP addresses. It shows visits per page, where visitors came from (Pinterest, Facebook, Google and so on) and clicks on our Gumroad and Amazon buttons. It is free for a site our size: its terms say a "small-to-medium business" is fine. Donations are optional.

**You do the sign-up yourself.** Use the business email. Never paste a password or code into chat or into any file.

## Steps

1. On your computer, open **https://www.goatcounter.com/signup**.
2. Fill in the form:
   - **Code:** type `brightorbitpuzzles`. This becomes your dashboard address, `brightorbitpuzzles.goatcounter.com`. If it's taken, try `brightorbitpuzzles-site`. Don't use your own name.
   - **Email:** the business email.
   - **Password:** a new password. Save it in your password manager.
   - Answer the small question on the form if it asks one, then click **Sign up**.
3. Open the email GoatCounter sends you and click the link to confirm the address.
4. Write down your code. It's the first part of your dashboard address: for `brightorbitpuzzles.goatcounter.com` the code is `brightorbitpuzzles`. In the dashboard it's also under **Settings → Site code**. **Don't** paste the script that page shows into anything; our site adds it for you.
5. Optional: in **Settings**, under **Tracking**, click to ignore your own IP address, so your own visits aren't counted.

## Then tell Town Hall one thing

> "The GoatCounter code is X"

(X is the code from step 4, for example `brightorbitpuzzles`. The code isn't a secret. It shows in the site's page code anyway.)

## What Town Hall runs

```
py site/build.py --set goatcounter=X
py site/check.py
```

The first command saves the code and rebuilds every page with the counter. The second must say `Visit counter: ON` and `RESULT: PASS`. Town Hall then pushes the site. The privacy page (brightorbitbooks.github.io/privacy.html#visits) switches by itself to a plain statement of what is counted.

To turn it off again: `py site/build.py --set goatcounter=` and push.

## How to check that the first visit shows up

1. About 2 minutes after Town Hall says the site is pushed, open **https://brightorbitbooks.github.io/printables/** on your phone. Use the normal browser with no ad blocker. If you did step 5, turn the phone's Wi-Fi off first and use mobile data, because visits from your home connection are now ignored.
2. On your computer, open `https://X.goatcounter.com` (your dashboard) and sign in.
3. The dashboard updates every few seconds. You should see 1 visit on `/printables/`.
4. Tap a "Pack 1 on Gumroad" button on the phone. A few seconds later an event named `gumroad-large-print-printable-puzzles-1` appears. Its referrer is the page the click came from.

**If nothing shows up:** some browsers and blockers stop visit counters. These include Brave, Firefox with strict tracking protection, uBlock Origin, and any browser set to send "Do Not Track". We respect Do Not Track on purpose. Try another browser on the phone. If it still shows nothing, tell Town Hall.
