# Class Diagram

Current domain model of Travel&Go. GitHub renders the diagram below automatically. The diagram focuses on the domain models, persistence boundaries and services that coordinate them.

```mermaid
classDiagram
    class Activity {
        <<abstract>>
        #_name : str
        #_price : Decimal
        #_starts_at : datetime
        #_city : str
        #_activity_id : str
        +name : str
        +city : str
        +location : str
        +price : Decimal
        +starts_at : datetime
        +activity_id : str
        +describe() str
        +to_dict() dict
        +activity_from_dict(data: dict)$ Activity
    }

    class GuideTour {
        +tips_included : bool
        +describe() str
        +to_dict() dict
        +to_activity(data: dict)$ GuideTour
    }

    class Pubcrawl {
        +drinks_included : int
        +describe() str
        +to_dict() dict
        +to_activity(data: dict)$ Pubcrawl
    }

    class HostEvent {
        +title : str
        +description : str
        +country : str
        +category : HostEventCategory
        +capacity : int
        +host_id : str
        +event_id : str
        +is_cancelled : bool
        +cancelled_at : datetime?
        +mark_cancelled(cancelled_at: datetime)
        +to_dict() dict
        +to_activity(data: dict)$ HostEvent
    }

    class HostEventCategory {
        <<enumeration>>
        GUIDED_CITY_AREA_TOUR
        MUSEUM_TOUR
        NIGHT_PUB_CRAWL
    }

    class TripStatus {
        <<enumeration>>
        DRAFT
        PURCHASED
    }

    class Trip {
        -_trip_id : str
        -_owner_id : str
        -_payment : Payment?
        +destination : str
        +destination_country : str?
        -_start_date : date
        -_end_date : date
        -_status : TripStatus
        -_activities : list~Activity~
        -_participant_ids : list~str~
        +trip_id : str
        +owner_id : str
        +payment : Payment?
        +amount_paid : Decimal?
        +start_date : date
        +end_date : date
        +status : TripStatus
        +activities : list~Activity~
        +participant_ids : list~str~
        +fits_dates(activity: Activity) bool
        +add_activity(activity: Activity)
        +remove_activity(activity: Activity)
        +add_participant(user_id: str)
        +remove_participant(user_id: str)
        +mark_purchased(amount_paid, points_redeemed, voucher_code, voucher_points, points_earned)
        +price_per_person() Decimal
        +total_price() Decimal
        +describe(participant_names: list~str~) str
        +alcoholic_events() int
        +to_dict() dict
        +from_dict(data: dict)$ Trip
    }

    class Payment {
        <<dataclass>>
        +price : Decimal
        +points_redeemed : int
        +voucher_code : str?
        +voucher_points : int
        +points_earned : int
        +amount_paid : Decimal
        +discount : Decimal
        +to_dict() dict
        +from_dict(data: dict)$ Payment
    }

    class User {
        +name : str
        +surname : str
        +birth_date : date
        +city : str
        +country : str
        +languages : list~str~
        -_user_id : str
        -_travel_points : int
        -_registered_on : date
        -_trips_purchased : int
        -_total_paid : Decimal
        -_password : PasswordHash?
        -_host_profile : HostProfile?
        +user_id : str
        +age : int
        +travel_points : int
        +registered_on : date
        +trips_purchased : int
        +total_paid : Decimal
        +has_password : bool
        +host_profile : HostProfile?
        +is_new_user(today: date) bool
        +earn_points(amount: int)
        +redeem_points(amount: int)
        +record_purchase(amount_paid)
        +age_on(day: date) int
        +attach_host_profile(profile: HostProfile)
        +to_dict() dict
        +from_dict(data: dict)$ User
    }

    class HostProfile {
        +user_id : str
        +public_name : str
        +nickname : str
        +city : str
        +country : str
        +languages : list~str~
        +positive_reference_count : int
        +negative_reference_count : int
        +stars : int
        +to_dict() dict
        +from_dict(data: dict)$ HostProfile
    }

    class ActivityReference {
        +reference_id : str
        +event_id : str
        +trip_id : str
        +author_id : str
        +stars : int
        +opinion : str
        +published_at : datetime
        +to_dict() dict
        +from_dict(data: dict)$ ActivityReference
    }

    class HostReference {
        +reference_id : str
        +event_id : str
        +trip_id : str
        +author_id : str
        +is_positive : bool
        +opinion : str
        +published_at : datetime
        +to_dict() dict
        +from_dict(data: dict)$ HostReference
    }

    class Tip {
        +tip_id : str
        +event_id : str
        +trip_id : str
        +tipper_id : str
        +host_id : str
        +amount : Decimal
        +host_amount : Decimal
        +platform_amount : Decimal
        +published_at : datetime
        +to_dict() dict
        +from_dict(data: dict)$ Tip
    }

    class HostEarning {
        +earning_id : str
        +host_id : str
        +event_id : str
        +trip_id : str?
        +amount : Decimal
        +participant_count : int
        +event_ends_at : datetime
        +recorded_on : datetime
        +is_available_to_collect(now: datetime) bool
        +to_dict() dict
        +from_dict(data: dict)$ HostEarning
    }

    class VoucherStatus {
        <<enumeration>>
        VALID
        REDEEMED
        EXPIRED
    }

    class Voucher {
        -_code : str
        -_issuer_id : str
        -_points : int
        -_issued_on : date
        -_redeemed_by : str?
        -_redeemed_on : date?
        +code : str
        +issuer_id : str
        +points : int
        +issued_on : date
        +redeemed_by : str?
        +redeemed_on : date?
        +expires_on : date
        +value : Decimal
        +status(today: date) VoucherStatus
        +check_redeemable_by(user_id: str, today: date)
        +redeem(user_id: str, today: date)
        +to_dict() dict
        +from_dict(data: dict)$ Voucher
    }

    class PasswordHash {
        -_salt : bytes
        -_digest : bytes
        -_n : int
        -_r : int
        -_p : int
        +create(password: str)$ PasswordHash
        +matches(password: str) bool
        +to_dict() dict
        +from_dict(data: dict)$ PasswordHash
    }

    class PurchaseReceipt {
        <<dataclass>>
        +trip_id : str
        +price : Decimal
        +voucher_discount : Decimal
        +points_redeemed : int
        +amount_paid : Decimal
        +points_earned : int
        +points_discount : Decimal
    }

    class DiscountLimits {
        <<dataclass>>
        +price : Decimal
        +max_discount : Decimal
        +voucher_discount : Decimal
        +limit_points : int
        +usable_points : int
        +amount_to_pay(points: int) Decimal
    }

    class HostProgress {
        <<dataclass>>
        +trips_purchased : int
        +trips_required : int
        +total_paid : Decimal
        +paid_required : Decimal
        +speaks_english : bool
        +meets_requirements : bool
    }

    class ActivityCatalog {
        -_activities : dict~str,Activity~
        +load(filename: str)$ ActivityCatalog
        +all() list~Activity~
        +get(activity_id: str) Activity
        +by_city(city: str) list~Activity~
        +cities() list~str~
    }

    class TripRepository {
        -_directory : str
        +save(trip: Trip)
        +load(trip_id: str) Trip
        +exists(trip_id: str) bool
        +list_ids() list~str~
    }

    class HostEventRepository {
        -_directory : str
        +save(event: HostEvent)
        +load(event_id: str) HostEvent
        +load_all() tuple
    }

    class UserRepository {
        -_directory : str
        +directory : str
        +save(user: User)
        +load(user_id: str) User
        +list_ids() list~str~
        +load_all() tuple
    }

    class VoucherRepository {
        -_directory : str
        +save(voucher: Voucher)
        +load(code: str) Voucher
        +exists(code: str) bool
        +list_codes() list~str~
        +load_all() tuple
    }

    class EventReferenceRepository {
        -_directory : str
        +save(reference)
        +load(reference_id: str)
        +list_for_event(event_id: str) list
    }

    class TipRepository {
        -_directory : str
        +save(tip: Tip)
        +load(tip_id: str) Tip
        +list_for_tipper(tipper_id: str) list~Tip~
        +summary_for_host(host_id: str) tuple
    }

    class HostEarningRepository {
        -_directory : str
        +save(earning: HostEarning)
        +load(earning_id: str) HostEarning
        +load_all() tuple
    }

    class Console {
        -_input : function
        -_output : function
        +say(text: str)
        +ask(prompt: str) str
        +ask_secret(prompt: str) str
    }

    class App {
        -_user : User?
        -_today : date
        +run()
        -_plan_trip()
        -_manage_host_profile()
        -_create_host_event()
        -_show_my_host_events()
        -_cancel_host_event()
        -_show_my_host_earnings()
        -_publish_activity_reference()
        -_publish_host_reference()
        -_send_tip_for_event()
        -_add_host_event(trip: Trip)
        -_purchase(trip: Trip)
    }

    class profile_service {
        <<module>>
        +create_profile(users, name, surname, birth_date, city, country, languages, password, today) User
        +log_in(user, password)
        +set_first_password(users, user, password)
        +host_progress(user: User) HostProgress
    }

    class host_profile_service {
        <<module>>
        +create_host_profile(users, user, nickname) HostProfile
    }

    class trip_planning_service {
        <<module>>
        +catalog_dates(catalog, city) tuple?
        +start_trip(owner, destination, start_date, end_date, trips, destination_country) Trip
        +available_activities(trip, catalog) list~Activity~
        +available_host_events(trip, events) list~HostEvent~
        +add_host_event_to_trip(trip, event_id, events) HostEvent
        +candidate_participants(trip, profiles) list~User~
        +find_trips_of(user_id, trips) tuple
    }

    class host_event_service {
        <<module>>
        +create_host_event_occurrences(...) list~HostEvent~
        +cancel_host_event_occurrence(events, trips, host, event_id, now) HostEvent
    }

    class host_event_capacity_service {
        <<module>>
        +confirmed_participant_count(event_id, trips) int
        +check_host_event_capacity_for_trip(trip, trips, events)
        +add_participant_with_capacity(trip, user, trips, events)
    }

    class event_reference_service {
        <<module>>
        +publish_activity_reference(...) ActivityReference
        +publish_host_reference(...) HostReference
    }

    class host_earning_service {
        <<module>>
        +record_activity_earnings(...) list~HostEarning~
        +earnings_for_host(host_id, earnings) tuple
    }

    class tip_service {
        <<module>>
        +send_tip(...) Tip
    }

    class purchase_service {
        <<module>>
        +discount_limits(trip, buyer, voucher) DiscountLimits
        +purchase_trip(trip, buyer, today, ...) PurchaseReceipt
        +purchase_and_save(trip, buyer, trips, users, vouchers, today, ...) PurchaseReceipt
    }

    class age_check_service {
        <<module>>
        +min_age_for(activity) int
        +check_age_for(activity, user)
        +load_participants(trip, users, known) list~User~
        +add_activity_checked(trip, activity, users)
        +check_trip_ages(trip, users, known)
    }

    class voucher_service {
        <<module>>
        +issue_voucher(user, today, vouchers, users) Voucher
        +find_voucher(code_text, vouchers) Voucher
        +vouchers_issued_by(user_id, vouchers) tuple
    }

    class config {
        <<module>>
        +POINTS_PER_TRIP : int
        +MIN_TRIP_PRICE_FOR_POINTS : Decimal
        +POINT_VALUE : Decimal
        +MAX_DISCOUNT_PERCENT : int
        +VOUCHER_POINTS : int
        +VOUCHER_VALID_DAYS : int
        +NEW_USER_MAX_DAYS : int
        +HOST_MIN_TRIPS : int
        +HOST_MIN_TOTAL_PAID : Decimal
        +HOST_LANGUAGE : str
        +HOST_EVENT_GUIDED_CITY_AREA_TOUR_MIN_PRICE : Decimal
        +HOST_EVENT_GUIDED_CITY_AREA_TOUR_MAX_PRICE : Decimal
        +HOST_EVENT_MUSEUM_TOUR_MIN_PRICE : Decimal
        +HOST_EVENT_MUSEUM_TOUR_MAX_PRICE : Decimal
        +HOST_EVENT_NIGHT_PUB_CRAWL_MIN_PRICE : Decimal
        +HOST_EVENT_NIGHT_PUB_CRAWL_MAX_PRICE : Decimal
        +HOST_TIP_ALLOWED_AMOUNTS : tuple
        +PUBCRAWL_MIN_AGE : int
        +PASSWORD_MIN_LENGTH : int
        +PASSWORD_MAX_LENGTH : int
        +MAX_LOGIN_ATTEMPTS : int
    }

    Activity <|-- GuideTour
    Activity <|-- Pubcrawl
    Activity <|-- HostEvent
    HostEvent --> HostEventCategory : category
    Trip --> TripStatus : status
    Trip o-- Activity : activity snapshots
    Trip *-- Payment : payment record
    User o-- PasswordHash : password credentials
    User *-- HostProfile : optional profile
    Voucher --> VoucherStatus : status

    ActivityCatalog o-- Activity : catalogue entries
    TripRepository ..> Trip : saves and loads
    HostEventRepository ..> HostEvent : saves and loads
    UserRepository ..> User : saves and loads
    VoucherRepository ..> Voucher : saves and loads
    EventReferenceRepository ..> ActivityReference : persists
    EventReferenceRepository ..> HostReference : persists
    TipRepository ..> Tip : persists
    HostEarningRepository ..> HostEarning : persists

    profile_service ..> UserRepository : saves profiles
    profile_service ..> HostProgress : returns
    host_profile_service ..> HostProfile : creates
    host_profile_service ..> UserRepository : persists profile
    trip_planning_service ..> Trip : creates and searches
    trip_planning_service ..> ActivityCatalog : reads
    trip_planning_service ..> HostEventRepository : reads occurrences
    host_event_service ..> HostEventRepository : creates and cancels occurrences
    host_event_service ..> TripRepository : checks confirmed purchases
    host_event_capacity_service ..> TripRepository : counts confirmed seats
    host_event_capacity_service ..> HostEventRepository : validates canonical occurrence
    event_reference_service ..> EventReferenceRepository : persists references
    event_reference_service ..> TripRepository : validates purchased trip
    event_reference_service ..> UserRepository : updates host counters
    host_earning_service ..> HostEarningRepository : persists ledger entries
    tip_service ..> TipRepository : persists tips
    tip_service ..> EventReferenceRepository : checks positive host reference
    tip_service ..> HostEarningRepository : records host share
    purchase_service ..> TripRepository : saves trip
    purchase_service ..> UserRepository : saves buyer
    purchase_service ..> VoucherRepository : saves redeemed voucher
    purchase_service ..> HostEventRepository : validates event occurrences
    purchase_service ..> HostEarningRepository : records activity share
    purchase_service ..> age_check_service : checks participant ages
    purchase_service ..> config : reads financial rules
    voucher_service ..> VoucherRepository : finds and saves vouchers
    voucher_service ..> UserRepository : saves issuer

    App ..> Console : asks and shows
    App ..> profile_service : uses
    App ..> host_profile_service : uses
    App ..> trip_planning_service : uses
    App ..> host_event_service : uses
    App ..> host_event_capacity_service : uses
    App ..> event_reference_service : uses
    App ..> host_earning_service : displays ledger
    App ..> tip_service : sends tips
    App ..> purchase_service : purchases trips
    App ..> voucher_service : uses
    App ..> Trip : displays and edits

    User "1" --> "0..1" HostProfile : host profile
    HostProfile "1" --> "0..*" HostEvent : hosts
    HostEvent "1" --> "0..*" ActivityReference : receives
    HostEvent "1" --> "0..*" HostReference : receives
    HostEvent "1" --> "0..*" Tip : receives
    HostEvent "1" --> "0..*" HostEarning : activity earnings
    HostReference ..> HostProfile : updates counters
    ActivityReference ..> EventReferenceRepository : independent record
    HostReference ..> EventReferenceRepository : independent record
    Tip ..> HostEarning : host share is ledgered

```

## Notes

- **Inheritance:** `GuideTour`, `Pubcrawl` and `HostEvent` extend `Activity`. A host event occurrence can therefore be included in a trip's activity list and pricing.
- **Trip destination:** `Trip.destination_country` is optional. Old trip JSON files without this field load with an unknown country. Host event matching checks country only when both the trip country and event country are available.
- **Aggregation:** a `Trip` holds activity snapshots. A purchased trip also keeps a `Payment` record describing the simulated payment. Host-event occurrences remain independently stored in `HostEventRepository`.
- **Users and trips:** a `Trip` stores participant IDs, never `User` objects. The link is therefore not drawn as a direct object association.
- **Host profile:** `User` has at most one `HostProfile`. The profile freezes the public name, nickname, city, country and languages from the moment it is created. It keeps only positive/negative reference counters; stars are derived from those counters.
- **References:** full activity and host reference records live in `EventReferenceRepository`. The author ID is an internal field and is not exposed in the public reference display. The host profile is not the reference archive.
- **Tips:** `TipRepository` stores the tip and split amounts independently from the trip. A tip is available only after a positive host reference for a completed occurrence in a confirmed trip.
- **Host earnings:** `HostEarningRepository` is an independent ledger. Activity shares and tip shares are not represented only by fields on a trip, because those records must outlive the trip data.
- **Capacity:** confirmed participant seats are counted across all saved trips. Draft trips do not reserve seats. The canonical occurrence in `HostEventRepository` is checked when adding or purchasing.
- **Recurrence:** weekly recurrence creates separate `HostEvent` objects. Each occurrence has its own ID, capacity, cancellation state, references, tips and earnings.
- **Cancellation:** a host may cancel only their own future occurrence before it starts and only if there are no confirmed purchases. The occurrence is retained with a cancellation timestamp; sibling occurrences are not changed.
- **Money:** prices and ledger amounts use `Decimal`. Activity host shares are 75 % of list price; tip host shares are 80 % of the tip. Host activity income becomes available after the occurrence ends.
- **Dates and times:** trip and activity dates are local. Host event start and end values are naive local `datetime` objects; no time-zone conversion is performed.
- **Static and class members** are marked with `$` where they are included in the diagram.
- **Layers:** `models/` contains domain state and rules, `repositories/` own JSON persistence, `services/` coordinate business operations and `cli/` handles input/output. Models and services do not read from the keyboard or print to the screen.
