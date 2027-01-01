# Travel&Go: requirements

Last updated: January 2027

This document defines what Travel&Go must do. It is the reference for the design, the code and the tests, and it must be updated in the same branch as any change to the model.

Requirement IDs are grouped by area (`TRP-03`, `VCH-02`...), so adding a requirement never forces renumbering the others. The status of each requirement is **Done**, **Partly done** or **Planned**; the delivery order is in the roadmap of the [README](../README.md).

## 1. Scope

**In scope:** planning the activities of a trip once the user has chosen the destination and the length of the stay; a loyalty system built around points, discounts and transferable vouchers; and a local-host system with profiles, bookable event occurrences, references, tips and an independent earnings ledger.

**Out of scope:** accommodation, transport, real payment processing, external identity verification and password recovery, trip cancellations or refunds, activity recommendations and a graphical interface (see [Known limitations](#6-known-limitations)).

## 2. Glossary

| Term | Meaning |
|---|---|
| Activity | A bookable plan at the destination, with a price per person and a date and time. Activities can come from the platform catalogue or be created by a host. |
| Catalogue activity | An activity maintained by the platform. The current catalogue includes guided tours and pub crawls. |
| Host event | An occurrence created by a local host from one of the supported event categories. It is also an activity that can be added to a trip. |
| Trip | A destination city, an optional destination country, a date range, a set of activities and a set of participants. |
| Owner | The user who owns and purchases a trip. Only the owner pays and earns the purchase benefits. |
| Participant | A registered user taking part in a trip. The owner is also a participant. |
| Travel points | The loyalty balance of a user. They can be exchanged for purchase discounts or turned into vouchers. |
| Voucher | A single-use code that carries a fixed number of points. It is issued by one user and can only be redeemed by an eligible new user other than its issuer. |
| New user | A user with no purchases who registered 30 days ago or less. |
| Host | A user with a `HostProfile` who meets the platform's requirements to create and manage host events. |
| Event occurrence | One independently bookable instance of a host event. Every occurrence has its own ID, capacity, references, tips and earnings. |
| Activity reference | A participant's 1-to-5-star rating and opinion about a completed host event occurrence. |
| Host reference | A participant's positive or negative opinion about the host of a completed occurrence. |
| Tip | Money given on top of the activity price after a positive host reference. 80 % goes to the host and 20 % to Travel&Go. |
| Host earnings | A persistent ledger of the host's share of activity sales and tips, separate from trip files. |

## 3. Functional requirements

### 3.1 Activities (ACT)

| ID | Requirement | Status |
|---|---|---|
| ACT-01 | An activity has a name, a city, a venue, a price per person and a date and time. | Done |
| ACT-02 | The platform catalogue supports guided tours and pub crawls. Host-created occurrences support guided city/area tours, museum tours and night pub crawls. | Done |
| ACT-03 | An activity is saved with its type and restored as an object of the right class. | Done |
| ACT-04 | A price is a non-negative decimal with at most two decimals. A name cannot be empty or only spaces. Prices are saved as text (for example `"25.90"`), and files that saved them as numbers still load. | Done |
| ACT-05 | Catalogue activities come from `catalog/activities.json`, which is maintained by the platform. Users choose catalogue activities; they do not create them. The catalogue can be browsed by city. | Done |
| ACT-06 | An activity exists independently and can belong to several trips. Each trip stores its own activity snapshot. | Done |
| ACT-07 | Each activity has an ID that is safe to use in a file name. The catalogue gives it a fixed ID and a new activity gets a generated one. | Done |

### 3.2 Trips (TRP)

| ID | Requirement | Status |
|---|---|---|
| TRP-01 | A trip has a destination city, an optional destination country, a start date, an end date and a unique ID (a UUID stored as text). | Done |
| TRP-02 | The date of every activity must fall inside the trip dates, limits included. It is checked when the activity is added. | Done |
| TRP-03 | The owner is added automatically as the first participant and cannot be removed from the trip. All participants can edit a draft trip, but only the owner can purchase it. | Done |
| TRP-04 | Participants are registered users stored by ID. A duplicate participant or the removal of an unknown one is rejected. | Done |
| TRP-05 | A trip is a **draft** (activities and participants can change) or **purchased** (locked, nothing can change). | Done |
| TRP-06 | The price per person is the sum of the prices of the activities. The total price is that amount multiplied by the number of participants. | Done |
| TRP-07 | Each trip is saved in `data/trips/<trip_id>.json` and can be loaded by its ID. Loading a missing trip is an error. Older files without `destination_country` still load with an unknown country. Files from earlier versions also retain the existing compatibility rules: a numeric `id_number` becomes the ID and an activity without a city takes the destination city of its trip. | Done |
| TRP-08 | Showing a trip lists the names of its participants, not their IDs. A participant without a saved user is shown by ID instead of failing. | Done |
| TRP-09 | A trip can describe itself, calculate its cost and count its alcoholic activities. | Done |
| TRP-10 | A trip cannot start in the past. | Done |
| TRP-11 | A host event can be offered to or added to a trip only when its city matches the trip destination. City comparison ignores case and surrounding spaces but preserves diacritics. When the trip country is known and the event country is available, the countries must also match, ignoring case and surrounding spaces. A legacy trip or a trip with an unknown country is not rejected solely because it has no country value. | Done |

### 3.3 Users (USR)

| ID | Requirement | Status |
|---|---|---|
| USR-01 | A user has a name, a surname, a birth date, a city, a country, languages and a registration date. | Done |
| USR-02 | Each user has a unique ID (a UUID). No personal data is used as an identifier. | Done |
| USR-03 | The age is calculated from the birth date. | Done |
| USR-04 | Languages are entered as language codes and are validated. English is represented by `en` for host eligibility. | Done |
| USR-05 | Each user is saved in its own file, `data/users/<user_id>.json`. The ID is validated before it is used as a file name. | Done |
| USR-06 | Every profile is protected by a password of 8 to 128 characters, typed twice when the profile is created. Only a salted scrypt hash is saved, and the console does not show what is typed. Choosing a profile asks for the password, with 3 attempts, and then goes back to the start screen. A profile saved before passwords existed gets its password the first time it is chosen. | Done |
| USR-07 | A user keeps two counters: trips purchased and total amount paid. They change only when a trip is purchased. | Done |
| USR-08 | The date of birth is declared by the user and cannot be verified. It is used only to check the age limit of pub crawls, and it never gives points. | Done |

### 3.4 Purchase and host earnings (PUR)

| ID | Requirement | Status |
|---|---|---|
| PUR-01 | Only the owner buys a draft trip. The owner pays the total price after any points and voucher discounts have been applied. | Done |
| PUR-02 | The payment is simulated; no real payment transaction or payment credentials are processed or stored. The purchased trip keeps a `Payment` record of its original price, applied discounts, points earned and amount actually paid. | Done |
| PUR-03 | A purchase locks the trip, adds one to the trips purchased, adds the amount actually paid to the total paid, awards the points and consumes the points and voucher that were applied. A rejected purchase changes nothing. The trip keeps a complete record of the simulated payment. | Done |
| PUR-04 | Only the owner can cancel a trip. Up to 48 hours before 00:00 of the first day of the trip, the cancellation gives a full refund: the amount paid is returned, the points redeemed are given back and the points earned are taken away (the cancellation is rejected if they were already spent). A voucher that was used is not given back. After that time the trip can still be cancelled, but without any refund and keeping the points earned. In both cases the trip is deleted from the saved files and it stops counting as a purchased trip and as money paid. The time is the one of the computer. | Planned |
| PUR-05 | A trip needs at least one activity to be purchased. | Done |
| PUR-06 | For a confirmed purchase containing a host event, the host earns 75 % of the event's original list price per participant, regardless of trip discounts. Travel&Go retains 25 %. The host share is rounded to cents using `ROUND_HALF_UP` and becomes available to collect after the occurrence ends. Earnings are saved in an independent ledger, not only in the trip file. | Done |
| PUR-07 | Only confirmed purchases reserve host-event seats and create activity earnings. Draft trips do not reserve seats or accrue income. Capacity is checked globally across all saved trips both when adding a participant and when confirming a purchase. | Done |

### 3.5 Points (PNT)

| ID | Requirement | Status |
|---|---|---|
| PNT-01 | Points change only by earning or redeeming. The balance is never negative and invalid amounts are rejected. | Done |
| PNT-02 | The owner earns a fixed number of points for each trip purchased, only if the total price of the trip, before any discount, reaches a minimum. | Done |
| PNT-03 | Points are earned only by purchasing trips. There are no points for a birthday or for anything else that cannot be verified, because an account costs nothing to create. | Done |
| PNT-04 | A host earns points only by purchasing trips, like any other user. Tips and host earnings are handled in euros and never become points. | Done |

### 3.6 Discounts (DSC)

| ID | Requirement | Status |
|---|---|---|
| DSC-01 | When buying a trip, a user can exchange points for a discount: one point is worth 0.05 EUR. The user chooses how many points to apply, up to the limit of DSC-03. | Done |
| DSC-02 | Hosts get no extra discount: they buy like any other user. | Done |
| DSC-03 | The discount of a purchase, adding points and voucher, never exceeds 10 % of the total price. A voucher worth more than that limit cannot be used on that trip, and the error explains the minimum trip price on which it fits. | Done |
| DSC-04 | Money amounts are handled with `Decimal` and rounded down to cents when calculating the maximum discount. | Done |

### 3.7 Vouchers (VCH)

| ID | Requirement | Status |
|---|---|---|
| VCH-01 | A user can turn 100 points (worth 5.00 EUR at the current point value) into a voucher. The points are deducted from the user when the voucher is issued, and the operation is rejected if the balance is not enough. | Done |
| VCH-02 | A voucher has a code, a value in points and an issue date. It expires seven days after issue and can be used only once. | Done |
| VCH-03 | The voucher code can be given to anyone, but only a new user can redeem it (no purchases and registered 30 days ago or less). The issuer cannot redeem their own voucher. | Done |
| VCH-04 | A voucher is redeemed when buying a trip and gives the same discount as the same number of points. It counts towards the limit of DSC-03. | Done |
| VCH-05 | The points of a voucher that expires unused are lost; they are not returned to the issuer. | Done |

### 3.8 Hosts and host events (HST)

| ID | Requirement | Status |
|---|---|---|
| HST-01 | Host eligibility is calculated dynamically: at least 5 trips purchased, at least 200 EUR actually paid in total (cancelled trips do not count) and English (`en`) among the user's languages. A user who loses eligibility cannot create new events, but can continue viewing existing events and earnings and can cancel eligible future occurrences. | Done |
| HST-02 | A host profile is linked to its user and stores a snapshot of the host's name, nickname, city, country and languages. The city and country are frozen when the profile is created. The profile keeps positive and negative host-reference counters; its star rating is calculated from those counters. | Done |
| HST-03 | After a host event occurrence has finished and the trip purchase is confirmed, each participant can publish one activity reference (1 to 5 stars and an opinion) and one host reference (positive or negative and an opinion) for that occurrence. References cannot be edited or duplicated, and the host cannot review themselves. The author is not exposed in public reference data. Full references are stored independently; the host profile keeps only aggregate counters. Publishing and persistence are implemented; a complete public interface for browsing the opinion texts on host profiles remains incomplete. | Partly done |
| HST-04 | A host can create events in the city and country frozen in their profile. The supported categories are exactly guided city/area tour, museum tour and night pub crawl. An occurrence has a title, description, meeting location, category, price per person, local start and end date/time, host identity and capacity. Weekly recurrence is optional and its end date is inclusive. Each occurrence is independent, with its own capacity, reservations, references and earnings. A host cannot join their own event. Host occurrences are integrated into trips as activities. | Done |
| HST-05 | Host-event prices are constrained by category: guided city/area tour 5.00–10.00 EUR, museum tour 5.00–10.00 EUR and night pub crawl 10.00–20.00 EUR. Capacity is 15 seats for tours and 25 for pub crawls. Only confirmed purchases occupy seats; an operation that would exceed global capacity is rejected. | Done |
| HST-06 | A host receives 75 % of the original list price of each confirmed event seat, independently of discounts, and 80 % of each valid tip. Hosts receive no extra purchase discount. Activity income is collectable after the occurrence ends. | Done |
| HST-07 | A host's star rating is `max(0, min(5, floor(P/10) - floor(N/5)))`, where `P` and `N` are the positive and negative host-reference counts. It is calculated from the counters rather than stored as an independently editable value. Ranking hosts by stars when offering otherwise comparable events is not implemented. | Partly done |
| HST-08 | A host may cancel only their own future occurrence, before it starts and only when it has no confirmed purchases. Cancellation is recorded on the occurrence and does not delete it. Draft trips that contain a snapshot of the cancelled occurrence cannot later purchase it. Cancelling one recurrence occurrence does not cancel the others. | Done |
| HST-09 | Host earnings are stored independently from trips. The host can see pending and available totals and occurrence-level activity earnings, without depending on the continued existence of a trip. Income records preserve the amount and purchase context. | Done |

### 3.9 Tips (TIP)

| ID | Requirement | Status |
|---|---|---|
| TIP-01 | After publishing a positive host reference, a participant of a confirmed trip can give a tip of 5 or 10 EUR, and no other amount, for a completed host event occurrence. | Done |
| TIP-02 | A host cannot tip themselves. | Done |
| TIP-03 | Each tip is split: 20 % for the platform and 80 % for the host. The host share is rounded to cents using `ROUND_HALF_UP`. Tips are paid in euros, do not count towards the 200 EUR of HST-01, give no points to anyone and receive no discount. | Done |
| TIP-04 | Tipper identities are not disclosed to the host. The host sees the number of tips and the total host share, never who gave each one; only the person who gave a tip can see their own tip history. | Done |
| TIP-05 | A participant can tip only once per event occurrence. Tips and tip-related host earnings are saved independently from trips, so their records remain available even if trip data later changes or disappears. | Done |

### 3.10 Recommendations (REC)

| ID | Requirement | Status |
|---|---|---|
| REC-01 | The platform suggests activities with simple rules: the kind of activity the user has bought most and the city of their destination. There is no machine learning. | Planned |

### 3.11 Interface (UI)

| ID | Requirement | Status |
|---|---|---|
| UI-01 | A console interface lets the user create or select a profile, build a trip from catalogue and host activities, purchase it, and use travel points and vouchers. Hosts can create, view and cancel eligible host-event occurrences and review their earnings. Participants can publish references and send eligible tips. | Done |
| UI-02 | The profile screen works as the loyalty dashboard: points, trips purchased, total paid and progress towards becoming a host. | Done |
| UI-03 | The business logic lives in a `services/` package and the console only reads and prints in a `cli/` package, so the console can be replaced by a desktop application. The participants of a trip are chosen from the list of saved profiles. | Done |
| UI-04 | A graphical interface is to be evaluated after the planned functional features are complete. | Planned |
| UI-05 | The console shows only ASCII characters, so it looks the same in every terminal, and amounts are written in EUR. | Done |

## 4. Configurable values

Every configurable rule lives in `config.py`, so changing a value does not mean searching through the code.

| Value | Content | Status |
|---|---|---|
| Points per purchased trip | 40 | Agreed |
| Minimum trip price to earn those points | 25.00 EUR, before discounts | Provisional |
| Value of a point | 0.05 EUR | Agreed |
| Maximum discount of a purchase (points and voucher together) | 10 % of the total trip price | Agreed |
| Points of a voucher | 100 (5.00 EUR at the current point value) | Provisional |
| Voucher validity | 7 days, including the last valid day | Agreed |
| Maximum age of the registration of a new user | 30 days, with no previous purchases | Agreed |
| Share of an activity that the platform keeps | 25 % | Agreed |
| Share of the original host-event price paid to the host | 75 % | Agreed |
| Guided city/area tour price | 5.00–10.00 EUR per person | Agreed |
| Museum tour price | 5.00–10.00 EUR per person | Agreed |
| Night pub crawl price | 10.00–20.00 EUR per person | Agreed |
| Capacity of host tours | 15 participants per occurrence | Agreed |
| Capacity of host pub crawls | 25 participants per occurrence | Agreed |
| Host requirement: trips purchased | 5 | Agreed |
| Host requirement: total paid | 200 EUR | Agreed |
| Host requirement: language | `en` | Agreed |
| Tips allowed | 5 EUR or 10 EUR | Agreed |
| Host share of a tip | 80 % | Agreed |
| Platform share of a tip | 20 % | Agreed |
| Rating of an activity | 1 to 5 stars | Agreed |
| Stars of a host | `max(0, min(5, floor(P/10) - floor(N/5)))` | Agreed |
| Minimum age for a pub crawl | 18, on the day of the activity | Agreed |
| Password length | 8 to 128 characters, 3 attempts for each login | Agreed |

*Agreed values are decisions. Provisional ones are starting points that may change after testing.*

## 5. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | At run time the project uses only the Python standard library. `pytest` is a development dependency. |
| NFR-02 | Code, comments, documentation and commits are in English, follow PEP 8 and have type hints on parameters, returns and attributes. |
| NFR-03 | Models never print or read input. All input and output lives in the interface. |
| NFR-04 | A rejected operation does not change the state: data is validated before it is modified. Lists are copied when they enter or leave a class. |
| NFR-05 | Each family of errors has its own base exception, and each exception keeps the value that caused it. |
| NFR-06 | Money is handled with `decimal.Decimal`, not with `float`. |
| NFR-07 | Data files go in `data/` and are ignored by Git. When a field is added to a saved file, the old files still load with a sensible default where possible. |
| NFR-08 | No personal data is used as an identifier. Passwords are never saved or shown: only a salted scrypt hash is kept, and the console does not show what is typed. |
| NFR-09 | Logic that depends on the date or time (voucher expiry, new users, finished activities, the age on the day of an activity, event cancellation and earnings availability) receives the current date/time as a parameter where applicable, so it can be tested. |
| NFR-10 | Every feature comes with automated tests. |
| NFR-11 | Text files are read and written as UTF-8, so accents are the same on every system. |
| NFR-12 | Only the console reads the keyboard and writes to the screen. Models, services and repositories never use `print` or `input`, and an automated test checks it together with the order of the layers. |
| NFR-13 | Host references, tips and earnings are persisted independently from trips where their lifetime must outlive a trip record. |

## 6. Known limitations

- The payment is simulated; there is no payment provider or real transaction.
- Participants must be registered users, so children or older people without an account cannot be added as participants.
- Trip cancellations and refunds are not implemented. Host-event occurrence cancellation is a separate feature and is supported only before the occurrence starts and when there are no confirmed purchases.
- Trips can only be planned for cities present in the platform catalogue. A destination country can be entered when planning a trip, but it is optional; legacy trips without a country remain supported.
- Host opinions are stored independently and author identities are hidden, but a complete public interface for browsing the opinion texts on host profiles is not yet available.
- Hosts' stars are calculated from reference counters, but sorting comparable event offers by host stars is not implemented.
- Activity recommendations are not implemented; there is no machine-learning recommendation engine.
- The console is in English.
- There is no password recovery: the program has no e-mail or any other way to prove who a user is, so a forgotten password cannot be reset.
- Wrong passwords are limited to 3 for each time a profile is chosen. A person who restarts the program can keep trying, so this does not stop a determined attack.
- A profile saved before passwords existed gets its password the first time it is chosen, so the first person who chooses it becomes its owner. They were only demo profiles.
- The age is declared and cannot be verified, and the limit of 18 is the same in every country.
- `getpass` shows what is typed when the program runs in the output window of PyCharm. It has to be run in a real terminal.
- `User.age` and the default registration date read the clock, while most other date/time logic receives the date/time as a parameter.
- A user without a registration date in an older file counts as registered when the file is loaded, so there are no points for the past.
- `UserRepository` wraps `User.save` and `User.load`. Moving all file code from `User` into the repository is still pending.
- City and country names are compared without capitals or surrounding spaces, while preserving accents. For example, `Malaga` and `Málaga` are different city names.
- The catalogue is a sample file with fixed dates in 2027. Catalogue activities and host event occurrences are snapshots in a trip, so a purchased trip retains the activity details and prices that applied when it was purchased.
- Trip files saved before trips had dates cannot be loaded: they are rejected with an error that names the missing field. Older files that lack the newer optional destination-country field continue to load.
- Host-event start and end values are local naive date/time values; no time-zone conversion is performed.
- Host-event cancellations do not provide refunds or modify recurrence siblings. An occurrence with confirmed purchases cannot be cancelled.
- A failure between multiple JSON repository writes in one business operation may leave partially persisted state; the current storage layer does not provide a multi-file transaction.

## 7. Decision log

| # | Decision | Reason |
|---|---|---|
| D1 | The app organises activities only. | Accommodation and transport are out of scope. |
| D2 | To become a host: 5 trips, 200 EUR paid and English. Hosts create events in the city and country stored in their profile. | Replaces the first proposal of 10 trips and 5 vouchers redeemed, and the idea of claiming activities. |
| D3 | The 200 EUR count the amount actually paid, and cancelled trips do not count. | It reflects real spending and benefits the platform. |
| D4 | A voucher is made of points that are deducted at issue. Points of an expired voucher are lost. | Users are encouraged to spend points soon or to pass them on to a new user. |
| D5 | The extra discount for hosts was removed. | Hosts buy under the same discount rules as every other user. |
| D6 | Tips are paid to the host in euros (80 %) and the platform keeps 20 %. They never become points. | Tips are a separate payment and do not affect host eligibility or loyalty points. |
| D7 | Prices are per person and the owner pays for everyone. | The trip price depends on the number of participants. |
| D8 | A trip is a draft until it is purchased, then it is locked. | The price cannot change after paying. |
| D9 | Activities come from the platform catalogue or are created by hosts in the city and country of their profile. | The app grows as hosts organise activities where they live. |
| D10 | The payment is simulated. | The repository is public and the first usable version has to arrive soon. Profiles have passwords since D31. |
| D11 | Recommendations use simple rules. | There is not enough data for anything more complex. |
| D12 | The loyalty dashboard is the profile screen of the console. | One screen less to build. |
| D13 | The start of an activity cannot change once it is created, and it is the local time of the destination, without a time zone. | A trip can trust that its activities stay inside its dates. |
| D14 | A trip price is split into `price_per_person` and `total_price`, which replace `event_total_cost`. | The old name was misleading once prices became per person. |
| D15 | Trip files saved before trips had dates are rejected, and loading a missing trip raises an error. | Dates are mandatory and nothing sensible can be invented for old files, which only held demo data. |
| D16 | The catalogue is a versioned file, `catalog/activities.json`, outside `data/`. | It is part of the product and not user data, so it must be in Git. |
| D17 | A saved trip keeps a copy of its activities, with their IDs. | A purchased trip keeps its prices and times even if the catalogue changes. |
| D18 | Trips are saved by a `TripRepository` and a trip no longer saves itself. | The model does not touch the disk and the repository can be replaced. |
| D19 | Files from earlier versions still load when a sensible value exists. | A numeric ID becomes text and an activity without a city takes the destination of its trip. Optional destination country defaults to unknown. |
| D20 | A trip has an owner from the moment it is created. A file from an earlier version takes its first participant as the owner, and is rejected if it has none. | The owner is always a participant. Nobody can be invented for a trip without people. |
| D21 | The price that decides whether a trip earns points is the total price before discounts. | A discount must not make the owner lose the points of the purchase. |
| D22 | Removed together with the birthday points. | See D32. |
| D23 | A trip without activities cannot be purchased. | There would be nothing to pay for and it would count as a purchase. |
| D24 | A trip records the amount paid at the moment of the purchase. | The price of a shared activity can change later, but what was paid cannot. |
| D25 | The console is in English and shows only ASCII characters. | It matches the repository and it looks the same in every Windows terminal. |
| D26 | Participants are chosen by number from the saved profiles. Any participant can edit a draft, but only the owner purchases. | Nobody has to type or copy an ID, and the rights follow the rules of the owner and the participants. |
| D27 | Logging in is choosing a profile and typing its password. | See D31. |
| D28 | A purchase saves a redeemed voucher first (if any), then the trip and then the buyer. | A voucher must not remain reusable after it has paid for a trip; saving order makes partial failures visible. |
| D29 | The rules live in `services/` and `models/`, and the console only asks and shows. | The console can be replaced, and an automated test keeps the layers apart. |
| D30 | The console offers the cities of the catalogue as destinations, and a trip cannot start in the past. | A trip without activities to choose from would be useless. |
| D31 | Every profile has a password. Only a salted scrypt hash is saved, the password is typed twice and it is not shown. | The data folder holds personal data, and the minimum to protect it is a password. |
| D32 | Birthdays give no points. | The date of birth cannot be verified and an account costs nothing, so it could be exploited. |
| D33 | A point is worth 0.05 EUR and the discount of a purchase is at most 10 %. Hosts have no extra discount. | A moderate value that rewards loyalty without taking the profit of the platform. |
| D34 | The date of birth is kept to check the age limit of pub crawls, on the day of the activity. | Someone who turns 18 before the activity can take part, and the age cannot be verified. |
| D35 | A trip can be cancelled by its owner up to 48 hours before 00:00 of its first day with a refund, and after that without one. The trip is deleted. | This remains a planned feature; host-event cancellation is not trip cancellation. |
| D36 | The platform collects the price of a host activity, keeps 25 % and pays 75 % to the host when the occurrence takes place. Discounts are paid by the platform. | The loyalty programme does not take money from the hosts. |
| D37 | Hosts create events in the city and country stored in their profile. Claiming catalogue activities is not used. | The catalogue grows with the community and a city is identified together with its country. |
| D38 | Stars only show prestige: one for every 10 positive references, minus one for every 5 negative ones, from 0 to 5. | The rating is derived from reference counters and is not manually editable. |
| D39 | Tips are 5 or 10 EUR, the platform keeps 20 % and the host receives 80 %. | The host sees the total and not who gave each tip. |
| D40 | A participant gives two separate references: one about the activity (1 to 5) and one about the host (positive or negative). | The host is judged separately from the activity. |
| D41 | Three wrong passwords are allowed for each login, and there is no recovery. | The program has no e-mail, so it cannot prove who a user is. |
| D42 | A host profile snapshots the user's public name, nickname, city, country and languages. City and country do not change if the user later edits their personal profile. | Host-event location and eligibility identity should remain stable. |
| D43 | Weekly recurrence creates independent event occurrences, and the recurrence end date is inclusive. | Each occurrence has its own reservations, references, tips and earnings; cancelling or managing one must not implicitly change another. |
| D44 | Host events use local naive start/end date-times. | The platform does not perform time-zone conversion. |
| D45 | Host-event capacity counts confirmed purchases globally across trips; drafts do not reserve seats. | A seat must not be sold twice, even when participants book through different trips. |
| D46 | Host-event occurrences can be cancelled only by their creator, before they start and when they have no confirmed purchases. | Cancellation keeps the historical occurrence and avoids a refund workflow that is not part of this feature. |
| D47 | Activity earnings, tips and their host shares are recorded independently from trips. | Ledger history must not depend on a trip file remaining present. |
| D48 | A trip's destination country is optional, and event country matching is enforced only when the trip country and the event country are both available. | This preserves older trip files and supports destinations for which the country is not known at planning time. |
