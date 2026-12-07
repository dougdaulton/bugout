# Features

Everything Bugout does today, grouped by area. Pictures are in [SCREENSHOTS.md](SCREENSHOTS.md).

Bugout is a planning aid, not an official alert tool. For life-safety, rely on Alert Spokane / CodeRed and Watch Duty.

## Map (open to anyone)

- **No account needed:** `/map` and `/prepare` open for anyone; personal tools ask you to sign in.
- **Active fire layer:** NIFC WFIGS perimeters and incident points.
- **Official evacuation zones:** the SREC vector service behind Spokane County's lookup map, colored by level.
- **Weather alerts:** live National Weather Service alerts drawn as dashed areas (hurricane, tornado, winter and more).
- **Data age shown:** each layer says how old its data is and flags it when stale.
- **Empty zones explained:** SREC publishes zone polygons only while an order is active, and the map says so.
- **Rate limited:** signed-out reads come from server caches, capped per visitor (60 a minute, 1,000 an hour by default).

## Your places (signed in)

- **Landmarks:** home, rally point, person or place, dropped by tapping the map or looking up an address.
- **Graded by zone:** green Level 1 Ready, yellow Level 2 Set, red Level 3 Go, slate for no active order.
- **Never a false all-clear:** when evacuation data can't be loaded, places read amber "status unknown".
- **Home banner:** the top of the map states your home's level and the zone it sits in.
- **Shared places:** the admin can share landmarks with everyone in the group.

## Is the way out safe?

- **Route check:** between any two of your places, along the driving route (openrouteservice).
- **Hazards flagged:** fire perimeters and Level 2 or 3 zones the route passes through, by name.
- **Honest when partial:** without a routing key it draws a straight line and says it isn't drivable; if a hazard layer is down, the result says the check is incomplete.

## Preparedness

- **Bug out or shelter in place:** a base 72-hour kit plus add-ons for each hazard.
- **12 zones of concern:** Spokane, San Juan, Coastal Carolina, New York City, Cincinnati, Seattle, Las Vegas, Santa Fe, Waukesha, Pueblo, Miami and Naples, each with its own hazards.
- **Packing progress:** tick items off, see how many are packed, and print the list.
- **Sources listed:** adapted from Ready.gov (FEMA), the American Red Cross and the CDC.

## Accounts and admin

- **Sign-in:** Google, or a link emailed to you (Sane's sign-in).
- **Open or invite-only sign-up:** `SIGNUP=open` (the default) or `SIGNUP=invite`.
- **Members page:** see members and roles, pre-approve an address, remove a pending invite.
- **Service keys:** the openrouteservice key is stored encrypted, its health shown, and replaced from `/admin`.

## Languages and devices

- **Three languages:** English, plus Spanish and French (machine-translated, waiting for a person to check them).
- **Language picker:** follows the browser, or pick one.
- **Device preview:** admins (or anyone adding `?preview`) can view the map at phone, tablet or desktop size.
- **Accessible:** checked against WCAG 2.1 AA with axe-core on every pull request.

## Demo site

- **One-click entry:** "Enter as Admin" signs in as the fictional demo admin; data resets every 6 hours.
- **Simulate a fire:** a made-up fire placed upwind of your home, shaped by wind and terrain, with Level 1 to 3 rings.
- **Replay Aug 2026:** the real Old Trails Fire from NIFC's perimeters, on a sped-up clock with pause, restart and skip.
- **Run it yourself:** one Docker command, no accounts or keys ([DEMO.md](DEMO.md)).
