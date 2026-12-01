# Class Diagram
 
Current domain model of Travel&Go. GitHub renders the diagram below automatically.
 
```mermaid
classDiagram
    class Activity {
        +events_count : int$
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
        +__lt__(other) bool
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
 
    class money {
        <<module>>
        +CENT : Decimal$
        +parse_price(value) Decimal
        +price_from_json(value) Decimal
    }
 
    class TripStatus {
        <<enumeration>>
        DRAFT
        PURCHASED
    }
 
    class Trip {
        #_trip_id : str
        #_owner_id : str
        #_amount_paid : Decimal
        +destination : str
        #_start_date : date
        #_end_date : date
        #_status : TripStatus
        #_activities : list~Activity~
        #_participant_ids : list~str~
        +trip_id : str
        +owner_id : str
        +amount_paid : Decimal
        +start_date : date
        +end_date : date
        +status : TripStatus
        +activities : list~Activity~
        +participant_ids : list~str~
        +add_activity(activity: Activity)
        +remove_activity(activity: Activity)
        +add_participant(user_id: str)
        +remove_participant(user_id: str)
        +mark_purchased(amount_paid)
        +price_per_person() Decimal
        +total_price() Decimal
        +describe(participant_names: list~str~) str
        +alcoholic_events() int
        +to_dict() dict
        +from_dict(data: dict)$ Trip
    }
 
    class PurchaseReceipt {
        <<dataclass>>
        +trip_id : str
        +amount_paid : Decimal
        +points_earned : int
    }
 
    class purchase_service {
        <<module>>
        +purchase_trip(trip: Trip, buyer: User) PurchaseReceipt
    }
 
    class config {
        <<module>>
        +POINTS_PER_TRIP : int
        +MIN_TRIP_PRICE_FOR_POINTS : Decimal
        +POINTS_PER_BIRTHDAY : int
    }
 
    class TripRepository {
        #_directory : str
        +save(trip: Trip)
        +load(trip_id: str) Trip
        +exists(trip_id: str) bool
        +list_ids() list~str~
    }
 
    class ActivityCatalog {
        #_activities : dict~str,Activity~
        +load(filename: str)$ ActivityCatalog
        +all() list~Activity~
        +get(activity_id: str) Activity
        +by_city(city: str) list~Activity~
        +cities() list~str~
    }
 
    class trip_service {
        <<module>>
        +participant_names(trip, users_directory) list~str~
        +describe_trip(trip, users_directory) str
    }
 
    class identifiers {
        <<module>>
        +new_id() str
        +is_safe_id(value) bool
    }
 
    class User {
        +name : str
        +surname : str
        +birth_date : date
        +city : str
        +country : str
        +languages : list~str~
        +guide_profile : object
        #_user_id : str
        #_travel_points : int
        #_registered_on : date
        #_trips_purchased : int
        #_total_paid : Decimal
        #_last_birthday_award_year : int
        +user_id : str
        +age : int
        +travel_points : int
        +registered_on : date
        +trips_purchased : int
        +total_paid : Decimal
        +last_birthday_award_year : int
        +earn_points(amount: int)
        +redeem_points(amount: int)
        +record_purchase(amount_paid)
        +award_birthday_points(today: date) int
        +to_dict() dict
        +from_dict(data: dict)$ User
        +save(directory: str)
        +load(user_id: str, directory: str)$ User
    }
 
    class ActivityError
    class InvalidActivityNameError {
        +name : object
    }
    class InvalidActivityCityError {
        +city : object
    }
    class InvalidActivityIdError {
        +activity_id : object
    }
    class InvalidPriceError {
        +price : object
        +reason : str
    }
    class InvalidStartTimeError {
        +starts_at : object
        +reason : str
    }
    class InvalidTypeError {
        +type : str
    }
 
    class TripError
    class InvalidTripDatesError {
        +start_date : object
        +end_date : object
        +reason : str
    }
    class ActivityOutsideTripDatesError {
        +activity_name : str
        +starts_at : datetime
        +start_date : date
        +end_date : date
    }
    class NotTripOwnerError {
        +trip_id : str
        +user_id : str
    }
    class EmptyTripError {
        +trip_id : str
    }
    class ActivityNotInTripError {
        +activity_name : str
    }
    class TripLockedError {
        +trip_id : str
        +action : str
    }
    class InvalidTripFileError {
        +field : str
        +reason : str
    }
 
    class TripStorageError
    class TripNotFoundError {
        +trip_id : str
    }
    class InvalidTripIdError {
        +trip_id : object
    }
 
    class CatalogError
    class ActivityNotFoundError {
        +activity_id : str
    }
    class DuplicateActivityIdError {
        +activity_id : str
    }
    class InvalidCatalogFileError {
        +reason : str
    }
 
    class PointsError
    class InvalidPointsAmountError {
        +amount : int
    }
    class InsufficientPointsError {
        +amount : int
        +balance : int
    }
    class InvalidTravelPointsBalanceError {
        +balance : int
    }
 
    class ParticipantError
    class DuplicateParticipantError {
        +user_id : str
    }
    class ParticipantNotFoundError {
        +user_id : str
    }
    class OwnerRemovalError {
        +user_id : str
    }
 
    class UserStorageError
    class UserNotFoundError {
        +user_id : str
    }
    class InvalidUserIdError {
        +user_id : str
    }
    class InvalidUserFileError {
        +field : str
        +reason : str
    }
 
    Activity <|-- GuideTour
    Activity <|-- Pubcrawl
    Trip o-- Activity : activities
    Trip --> TripStatus : status
    ActivityCatalog o-- Activity : activities
    TripRepository ..> Trip : saves and loads
    purchase_service ..> Trip : locks
    purchase_service ..> User : counts the purchase and gives points
    purchase_service ..> PurchaseReceipt : returns
    purchase_service ..> config : reads the rules
    User ..> config : reads the birthday points
    trip_service ..> Trip : describes
    trip_service ..> User : looks up names
    Activity ..> identifiers : creates and checks IDs
    Trip ..> identifiers : creates IDs
    User ..> identifiers : creates and checks IDs
    TripRepository ..> identifiers : checks IDs
    Activity ..> money : validates prices with
    GuideTour ..> money : reads saved prices with
    Pubcrawl ..> money : reads saved prices with
 
    ActivityError --|> Exception
    InvalidActivityNameError --|> ActivityError
    InvalidPriceError --|> ActivityError
    InvalidActivityCityError --|> ActivityError
    InvalidActivityIdError --|> ActivityError
    InvalidStartTimeError --|> ActivityError
    InvalidTypeError --|> ActivityError
    TripError --|> Exception
    InvalidTripDatesError --|> TripError
    ActivityOutsideTripDatesError --|> TripError
    ActivityNotInTripError --|> TripError
    NotTripOwnerError --|> TripError
    EmptyTripError --|> TripError
    TripLockedError --|> TripError
    InvalidTripFileError --|> TripError
    TripStorageError --|> Exception
    TripNotFoundError --|> TripStorageError
    InvalidTripIdError --|> TripStorageError
    CatalogError --|> Exception
    ActivityNotFoundError --|> CatalogError
    DuplicateActivityIdError --|> CatalogError
    InvalidCatalogFileError --|> CatalogError
    InvalidTravelPointsBalanceError --|> Exception
    PointsError --|> Exception
    InvalidPointsAmountError --|> PointsError
    InsufficientPointsError --|> PointsError
    ParticipantError --|> Exception
    DuplicateParticipantError --|> ParticipantError
    OwnerRemovalError --|> ParticipantError
    ParticipantNotFoundError --|> ParticipantError
    UserStorageError --|> Exception
    UserNotFoundError --|> UserStorageError
    InvalidUserIdError --|> UserStorageError
    InvalidUserFileError --|> UserStorageError
```
 
## Notes
 
- **Inheritance:** `GuideTour` and `Pubcrawl` extend `Activity`.
- **Aggregation:** a `Trip` holds references to `Activity` objects that exist independently of it.
- **Trips and users:** a `Trip` stores only the IDs of its participants, never `User` objects. The link is therefore not drawn as an association, which avoids circular references and keeps `trip.py` independent of `user.py`.
- **Static and class members** are marked with `$`.
- **Read-only properties:** `User.user_id`, `User.age`, `User.travel_points`, `Activity.starts_at`, `Activity.city`, `Activity.activity_id` and, in `Trip`, `trip_id`, `start_date`, `end_date`, `status`, `activities` and `participant_ids` cannot be assigned. Points only change through `earn_points` and `redeem_points`, and `activities` and `participant_ids` return copies.
- **Validated properties:** `Activity.name` and `Activity.price` can be assigned, but every value is checked first, both in the constructor and in the setter, and a rejected value leaves the activity unchanged.
- **Prices:** a price is a `Decimal` with exactly two decimals. `parse_price` accepts a `Decimal`, an `int` or a text such as `"25.90"` and rejects floats, negative amounts and more than two decimals. Prices are saved as text, and `price_from_json` also reads the numbers written by older files.
- **Dates:** a trip has a start and an end date, with the end not before the start. An activity has a start date and time, in the local time of the destination and without a time zone, that cannot change. When an activity is added, it must start between the first and the last day of the trip, both included.
- **Lifecycle:** a `Trip` is a draft (`TripStatus.DRAFT`) until `mark_purchased()` makes it `PURCHASED`. A purchased trip is locked: adding or removing activities or participants, and purchasing it again, raise `TripLockedError`.
- **Trip prices:** every activity price is per person. `price_per_person()` adds them up and `total_price()` multiplies that by the number of participants.
- **IDs:** users, trips and activities have a text ID, generated as a UUID unless one is given (the catalogue gives its activities fixed IDs such as `valletta-historic-walk`). An ID may only have letters, digits, `-` and `_`, because it can become a file name.
- **Catalogue:** `ActivityCatalog` reads `catalog/activities.json`, which is versioned with the code, and finds activities by ID or by city. A trip is built by adding catalogue activities to it, and the dates rule still applies.
- **Repository:** `TripRepository` saves each trip in `data/trips/<trip_id>.json` and loads it by ID. A saved trip keeps a copy of its activities. An unknown ID raises `TripNotFoundError`.
- **Participant names:** a `Trip` only knows IDs, and `trip.py` does not import `user.py`, so `trip_service` looks the users up and passes their names to `Trip.describe`.
- **Owner:** the user who books a trip is its owner. The owner is always the first participant and cannot be removed. Only the owner can purchase the trip.
- **Purchase:** `purchase_service.purchase_trip` changes the trip and its owner together. The trip is locked and keeps a record of the amount paid, the user's purchase counters grow and the points are earned. A rejected purchase changes neither of them.
- **Points:** the numbers of the loyalty system live in `config`. A trip earns points only if its total price reaches a minimum, and a birthday gives points once, after the registration day.
- **Guide status:** `guide_profile` is `None` until the user becomes a guide.
- **Storage:** each user is saved in its own file, `data/users/<user_id>.json`. A user ID is checked before it is used as a file name. A trip file with a missing or unreadable field raises `InvalidTripFileError`, a user file raises `InvalidUserFileError`, and files saved by earlier versions still load when a sensible value exists.
- **Exceptions:** each family shares a base class, so related errors can be caught together (`ActivityError`, `TripError`, `TripStorageError`, `CatalogError`, `PointsError`, `ParticipantError`, `UserStorageError`).
