# Travel&Go

> A travel activity planner with a transferable loyalty system and personalised activity recommendations.

**Status:** the core domain model, JSON persistence, modular services and console application are implemented. The console supports trip planning and simulated purchases with travel points and transferable vouchers. Host profiles, events, tips, recommendations, trip cancellation and the graphical interface remain planned.
---

## Overview

Travel&Go helps any traveller, whether travelling alone or with others, plan what to do on a trip once the destination and the length of the stay are already decided. It combines activity management, budget tracking and a loyalty system designed to reward both individual and collective use of the platform.

This project is also being developed as my final degree project (TFG) for the Multiplatform Application Development programme (DAM).

## Scope

Travel&Go organises the **activities** of a trip: guided tours, pub crawls and similar plans. The user chooses the destination and how long to stay there, and the app helps plan what to do during that time, keeping track of the total cost.

It does **not** handle accommodation or transport.

## The problem

Once the destination is chosen, planning what to do there is usually fragmented across multiple apps and providers, with no unified view of the activities' budget or of the benefits a frequent traveller has accumulated.

Existing loyalty schemes, such as Booking.com's Genius programme, reward users in isolation: discounts are individual and non-transferable, so they generate no social value and give users no reason to bring others onto the platform.

## Target users

- Solo travellers
- Families
- Groups of friends planning the activities of a trip together
- Groups with specific needs, such as seniors travelling together who want a ready-made plan of activities at their destination

## What makes it different

- **Transferable rewards.** Points earned by a user can be turned into a discount voucher and passed on to a new user. The points are deducted from the issuer when the voucher is created, encouraging users to invite others to the platform.
- **Planned, personalised recommendations.** The platform will suggest activity packages and extras based on each user's history and preferences. This feature is still planned.
- **A path towards working with the platform.** Users who meet the purchase and spending requirements can progress towards becoming certified local guides, called hosts. Host profiles, events and tips are planned. Hosts do not receive an extra purchase discount.

## How the loyalty system works

1. **Earn points.** The owner earns 40 points when purchasing a trip whose total price before discounts is at least 25.00 EUR. Points cannot be earned in any other way.
2. **Spend points.** Each point is worth 0.05 EUR when used as a discount on a trip. Points and vouchers share a maximum discount of 10 % of the total trip price.
3. **Share.** A user can turn 100 points (worth 5.00 EUR) into a voucher and give its code to someone else. The points are deducted when the voucher is issued. It can be redeemed only once, by a new user with no previous purchases who registered within the last 30 days. It remains valid for seven days, and points from expired vouchers are lost.
4. **Become a host.** The profile dashboard shows progress towards the host requirements: at least five purchased trips, 200 EUR paid in total and English among the user's languages. Host profiles and activities are still planned. Hosts receive no additional purchase discount.

The loyalty rules and their configurable values are centralised in `config.py`.

## Current features

The current codebase models trips, activities and users:

- Activity hierarchy (`Activity`, `GuideTour`, `Pubcrawl`) with polymorphic behaviour
- Trip management with dates, a draft and purchased lifecycle, participants and price calculations
- Trip ownership and simulated purchases: only the owner pays, the trip is locked and the payment record is kept
- Travel points earned through qualifying purchases, with configurable values and minimum purchase price
- Discounts using travel points, with a shared 10 % limit for points and vouchers
- Transferable vouchers: users can issue, list and share vouchers, and eligible new users can redeem them when purchasing a trip
- Users with a unique ID, password protection, registration date, purchase history and a travel points balance
- Host eligibility progress shown in the loyalty dashboard
- JSON persistence for trips, users and vouchers
- An activity catalogue (`catalog/activities.json`) that can be browsed by city
- Custom exceptions for invalid data and rejected operations
- A console application to create profiles, plan trips, manage vouchers and purchase trips
- An age limit of 18 for pub crawls, checked on the day of the activity
- Automated tests with `pytest`

## Roadmap

- [x] Core domain model (activities, trips and users)
- [x] JSON persistence
- [x] Reorganise the code into modules and packages
- [x] Automated tests with pytest
- [x] Decimal prices and input validation
- [x] Trip dates and lifecycle (draft and purchased)
- [x] Activity catalogue and trip repositories
- [x] Trip purchase and points
- [x] Console interface with loyalty dashboard (first usable version)
- [x] Passwords and an age limit for pub crawls
- [x] Discounts and vouchers for new users
- [ ] Host profiles, events and tips
- [ ] Activity recommendations
- [ ] Trip cancellation
- [ ] Catalogue of five cities, with the platform's guides
- [ ] Graphical interface (final phase, to be evaluated)

## Documentation

- [Class diagram](docs/class_diagram.md): current UML diagram of the domain model
- [Requirements](docs/requirements.md): functional and non-functional requirements, configurable values and decision log

## Running the application

From the project folder:

```
python travel_and_go.py
```

Profiles and trips are saved as JSON files in the `data/` folder, which Git ignores.

Run it in a real terminal: the password is hidden while it is typed.

## Running the tests

The project has no runtime dependencies. To run the automated tests, install the development dependencies and run `pytest` from the repository root:

```
pip install -r requirements-dev.txt
pytest
```

The tests live in the `tests/` folder. Any files they write go to temporary folders, so the `data/` folder is never touched.

## Tech stack

- Python 3
- PyCharm
- Git and GitHub
- pytest (development only)

## Author

Jose Quintero. Built as a learning project and as a TFG.




