#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ElectroFleet.generated.h"

class UStaticMeshComponent;
class UInstancedStaticMeshComponent;
class UMaterialInterface;

// U50.3: ELECTRO's plan on the city: the electric vehicles of istanbul120 (Content/Data/istanbul120.json, its road
// geometry istanbul120.geo.json; the web's cityplay.js on the desktop) driving their routes by the timetable: from
// each stop's departure to the next one's arrival along the real road (densified every 8 m, its height traced on the
// city), in the right-hand lane 1.6 m off the centre line, hidden in tunnels; standing at the kerb while they serve,
// wait or charge. Plan minute 0 is 09:00. The routes are ribbons on the streets in each vehicle's colour; the HUD
// draws the panel, the pins and the routes on the maps from what this actor tells it. A van keeps 1.35 m from the
// walls and parked cars beside it (its lane squeezed in a narrow street) and waits for a car, someone walking or the
// player in front of it, making the time up after at half as fast again; the routes' streets have no parked cars.
UCLASS()
class ELECTROWORLD_API AElectroFleet : public AActor
{
	GENERATED_BODY()

public:
	AElectroFleet();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UStaticMesh>> TruckMeshes;  // one per vehicle, in its colour
	// four per vehicle (front left, front right, rear left, rear right), their pivot at the van's (the model's frame): each
	// on a hub at its centre, rolling as the van goes, the front ones steering
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UStaticMesh>> WheelMeshes;
	// the van model carries its own cab (van_v2: dashboard, seats, wheel and a "cab_nav" screen slot), so no separate one
	// is fitted; the driver's eyes in the model's frame (cm; the old van's: over its left seat)
	UPROPERTY(EditAnywhere, Category = "Electro") bool bOwnCab = false;
	UPROPERTY(EditAnywhere, Category = "Electro") FVector DriverEye = FVector(178.f, -45.f, 195.f);
	UPROPERTY(EditAnywhere, Category = "Electro") FVector SteeringAt = FVector(222.f, -45.f, 158.f);  // the steering wheel's hub
	// U62.12: the van's own steering wheel (its hub the origin, its axis local z), tilted back by SteeringTilt (pitch);
	// none: make_cab.py's; the cockpit camera's pitch when it settles (the cab's picture was taken at it)
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<UStaticMesh> SteeringMesh;
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<UStaticMesh> CabMesh;  // U62.17: the cab, in the driven van from its seat only
	UPROPERTY(EditAnywhere, Category = "Electro") float SteeringTilt = 60.f;
	UPROPERTY(EditAnywhere, Category = "Electro") float CockpitPitch = -12.f;
	// U62.17: how far the driver's look turns from the seat (deg): to the left till the view's edge is at the left
	// window's back (104 deg), to the right at the passenger's seat and window's (81 deg), up 10 (the cab's pictures end
	// there; "arkayı göremesin")
	UPROPERTY(EditAnywhere, Category = "Electro") float CockpitYawLeft = 59.f;
	UPROPERTY(EditAnywhere, Category = "Electro") float CockpitYawRight = 36.f;
	UPROPERTY(EditAnywhere, Category = "Electro") float CockpitPitchUp = 10.f;
	// how far down at each turn of the head (x: yaw, y: the lowest pitch, for a 16:9 view): below, the cab's pictures end
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<FVector2D> CockpitPitchMin;
	// U62.17: the cab's slots (cab_...) hidden (bHide) or the mesh's own: its pictures are a set made for the driver's eyes,
	// broken seen from anywhere else; only the driven van's, from its seat, shows them
	void ShowCab(UStaticMeshComponent* C, bool bShow) const;
	UPROPERTY(EditAnywhere, Category = "Electro") FIntPoint ClusterSize = FIntPoint(1200, 400);  // the cab's screens' pictures, px
	UPROPERTY(EditAnywhere, Category = "Electro") FIntPoint NavSize = FIntPoint(1000, 620);
	// U62.15: the side mirrors' cameras (the van's pods, cm, left then right), looking back: the cab's mirror glass
	// (slots cab_mirror_l, cab_mirror_r) shows them
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<FVector> MirrorCams;
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<UMaterialInterface> RouteMaterial;  // the route paint, "Color"
	// the chargers at the plan's stations (make_charger.py, import_charger.py): a unit for each of a place's stations on its
	// pavement facing the road, a green bay before each on the road
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<UStaticMesh> ChargerMesh;
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<UMaterialInterface> BayMaterial;
	UPROPERTY(EditAnywhere, Category = "Electro") float Rate = 1.f / 60.f;  // plan minutes a second: real time (2, 120 times it, sped the vans past)
	UPROPERTY(EditAnywhere, Category = "Electro") bool bClock = true;  // the time of day follows the plan's clock

	struct FStop { FString Node; float Arr = 0.f, Start = 0.f, Dep = 0.f, Soc = 0.f, SocDep = 0.f, Load = 0.f; };
	struct FNode { FString Id, Name; TCHAR Kind = 'c'; FVector Pos = FVector::ZeroVector; FVector Kerb = FVector::ZeroVector; float KerbYaw = 0.f; bool bOnRoute = false; float Ready = 0.f, Due = 0.f; };
	struct FSample { float T; FVector P; float Yaw; bool bUnder; bool bYard = false; };  // bYard: in the depot's yard (on its bay's line, not the lane's)
	struct FVehicle
	{
		FString Id;
		FLinearColor Colour;
		TArray<FStop> Stops;
		TArray<FSample> Samples;
		TArray<FVector2D> MapLine;  // the route in world cm (x, y), every ~40 m, for the maps
		float Km = 0.f;
		TObjectPtr<UStaticMeshComponent> Comp;
		FVector Pos = FVector::ZeroVector;
		float Yaw = 0.f;
		bool bUnder = false;
		// the van's looks: its wheels' hubs, headlamps, tail lamps' material (the brake light); how it went last frame
		TArray<TObjectPtr<USceneComponent>> Hubs;
		TArray<TObjectPtr<class USpotLightComponent>> Heads;
		TObjectPtr<class UMaterialInstanceDynamic> Tail;
		float Radius = 45.f, Spin = 0.f, Steer = 0.f, Speed = 0.f, Brake = 0.f, LastYaw = 0.f;
		FVector Last = FVector::ZeroVector;
		bool bSeen = false;
		float Lag = 0.f;  // plan minutes behind the timetable: waited for someone in front
		// U67: how fast its own time runs (0 waiting, 1 the timetable's, 1.5 making up a wait), eased: no stop and go from
		// one frame to the next; how long it holds after what was in front has gone; its heading, eased
		float Flow = 1.f, HoldFor = 0.f;
		bool bYawSet = false;
		float Off = 160.f;  // cm right of the route's line (the right-hand lane, less where walls come close)
		bool bMoving = false;  // on its way (not standing at a stop or in the yard): a van behind waits for it
	};
	struct FState { FString Status; float Soc = 0.f; float Load = 0.f; const FStop* Next = nullptr; const FStop* Here = nullptr; };

	// for the HUD and the camera
	const TArray<FVehicle>& Vehicles() const { return Fleet; }
	const TMap<FString, FNode>& Nodes() const { return NodeById; }
	FState StateOf(int32 Vi, float M) const;
	float Minute() const { return Min; }
	bool IsPlaying() const { return bPlaying; }
	// 2 m cells over the routes' streets (3.5 m left of the line to 4 m right): no traffic, no parked car, nobody
	// walking appears there
	const TSet<FIntPoint>& RouteCells() const { return OnRoute; }
	static FIntPoint RouteCell(const FVector& P) { return FIntPoint(FMath::FloorToInt(P.X / 200.f), FMath::FloorToInt(P.Y / 200.f)); }
	float TotalKm() const;
	float FirstDeparture() const { return First; }  // plan minute the first van leaves the depot
	bool IsDone() const { return bDone; }  // the last van is back: the day stands still (R: again)
	float Battery() const { return BatteryKwh; }
	int32 Served(float M) const;  // customers whose service has ended by minute M
	int32 CustomerCount() const { return Customers; }
	TCHAR CustomerState(const FString& Id, float M) const;  // 'w' waiting, 's' being served, 'd' delivered
	bool IsCharging(const FString& Id, float M) const;
	void TogglePlay() { bPlaying = !bPlaying && !bDone; }
	void Faster();
	void Slower();
	void Restart()
	{
		Min = Begin;
		bPlaying = true;
		bDone = false;
		for (FVehicle& V : Fleet)
		{
			V.Lag = 0.f;
		}
		DriverDone.Reset();
		StartRound(-1);
	}
	FString Clock(float M) const;
	// the player at the wheel of vehicle Vi (-1: nobody): the timetable leaves it alone; let go, it is back on it
	void Drive(int32 Vi)  // (the driven van's battery from where the timetable has it)
	{
		if (Vi >= 0 && Vi != Driven && Fleet.IsValidIndex(Vi))
		{
			DrivenSoc = StateOf(Vi, Min - Fleet[Vi].Lag).Soc;
		}
		Driven = Vi;
		GuideAt = -1;
		StartRound(Vi);
	}
	// the driven van's battery by the plan's own model: Consumption kWh a km driven, charged at ChargeKw (the stations'
	// power, from the plan's charging stops) linearly to full while it stands at a charger (within 9 m); kWh now
	float DriveEnergy(float Dt, float MovedCm, bool bParked);  // bParked: stood still, nothing pressed (charging only then)
	float SocOf(int32 Vi, float M) const;  // kWh: the driven van's own, else the timetable's
	bool IsDriven(int32 Vi) const { return Vi == Driven; }
	int32 DrivenIndex() const { return Driven; }
	// the player's own round with the van they drive (UpdateDriver): the next stop of its route to do (stood still within
	// 15 m of a customer's kerb for 5 s (moved: from the start again), it is handed over; at a charger, charged to the plan's level there; at the depot,
	// back), the hand-over under way (0-1; -1 none), how many they handed over
	const FNode* DriverGoal() const;
	float HandOver() const { return HandOverT; }
	int32 HandedOver() const { return DriverDone.Num(); }
	bool ChargingNow(int32 Vi, float M) const;
	float ConsumptionKwhKm() const { return Consumption; }
	float ChargerKw() const { return ChargeKw; }
	float Recharged() const;  // kWh the plan charges over the day
	int32 ChargeStops() const;  // the plan's charging stops
	void SetSteer(float Deg) { DrivenSteer = Deg; }  // the driven van's front wheels, degrees right
	UStaticMeshComponent* TruckOf(int32 Vi) const { return Fleet.IsValidIndex(Vi) ? Fleet[Vi].Comp.Get() : nullptr; }

private:
	bool Load();
	float Ground(const FVector2D& XY, float Last) const;

	TArray<FVehicle> Fleet;
	TMap<FString, FNode> NodeById;
	TMap<FString, TArray<FVector4f>> ServiceOf;  // customer -> (vehicle, arrival, start, departure)
	TMap<FString, TArray<FVector4f>> ChargeOf;  // station -> (vehicle, arrival, start, departure)
	float BatteryKwh = 41.3f;
	float Consumption = .59f, ChargeKw = 104.f;
	float DrivenSoc = 0.f;
	bool bDrivenCharging = false;
	TArray<FVector> ChargerAt;  // the charger units
	int32 Customers = 0;
	float Begin = -35.f, End = 480.f, Min = -35.f;
	bool bPlaying = true, bDone = false;
	int32 Driven = -1;
	int32 DriverStop = -1;  // the driven van's next stop to do (its index in its stops)
	float HandOverT = -1.f;
	TSet<FString> DriverDone, DriverOwed;  // customers the player handed over; the driven van's still to do (not the timetable's while it is driven)
	void StartRound(int32 Vi);
	void UpdateDriver(float Dt);
	TSet<FIntPoint> Roads;  // 5 m cells the traffic lanes cross (Load: the depot's legs on a road)
	TSet<FIntPoint> OnRoute;
	float First = 0.f;
	bool bParkedCleared = false;
	// the depot's yard (Load): the plan's depot point is Taksim's square, its monument on it; the vans' ways out start on
	// the street at the square's edge, their ways back end at the point. A flat, open place on the square between the
	// two, off the traffic's lanes, found by traces, a bay for each van side by side (3.4 m apart) facing the way out:
	// they stand there before the day and after it, drive out of it to the street and back into it; its lines painted
	bool PlaceYard();
	void PaintYard();
	bool bYard = false;
	FVector YardAt = FVector::ZeroVector, YardFwd = FVector::ForwardVector;
	void ClearParked();  // the parked cars on the routes' streets taken away (the first tick: the props are built by then)
	// the world's markers, as a driving game's (make_pin.py, import_pins.py): a pin over every place, 3 m up, turning and
	// bobbing, its face and colour the place's (the depot, a charger, a delivery point waiting, being served,
	// delivered), bigger further off so it stays in sight (to 4 km); the ring on the ground at the driven van's next stop
	struct FMarker
	{
		TObjectPtr<UStaticMeshComponent> Comp;
		TObjectPtr<class UMaterialInstanceDynamic> Face, Body;
		FString Node;
		TCHAR Kind = 'c', Shown = 0;
		int32 Van = -1;  // the van whose stop it is (U60: the driven van's own stand out, the others' faint)
		FVector At = FVector::ZeroVector;
		float Phase = 0.f;
	};
	TArray<FMarker> Markers;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Ring;
	// the pins' faces by kind (depot, charger, waiting, being served, delivered), held here: one no pin showed yet (the
	// delivered, for the day's first minutes) was gathered away as garbage, and the pin given it then drew a dead texture
	UPROPERTY() TArray<TObjectPtr<UTexture>> Faces;
	void MakeMarkers();
	void UpdateMarkers(float DeltaSeconds);
	// the driving guide, only while the player drives (make_arrow.py, import_pins.py): a row of arrows on the road ahead
	// of the driven van along its route to its next stop, in its route's colour, turning with the road, a pulse running
	// forward along them; GuideAt: the route's sample it is at (-1: from where its timetable has it)
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Arrows;
	UPROPERTY() TArray<TObjectPtr<class UMaterialInstanceDynamic>> ArrowLooks;
	int32 GuideAt = -1, GuideStop = -1, TurnDir = 0;
	float TurnCm = -1.f, GoalCm = 0.f;
	bool bGuideOnRoute = true;  // the driven van within 40 m of its route (U62.19)
	bool bGuideShown = false;
	void UpdateGuide();
public:
	bool HasMarkers() const { return Markers.Num() > 0; }
	// the way to the player's next stop along the route (UpdateGuide): its samples from the van's place to the stop
	// (the driven van's), the next turn (metres to it, -1 left, 1 right; none: -1 m) and the metres to the stop
	int32 GuideFrom() const { return GuideAt; }
	int32 GuideTo() const { return GuideStop; }
	float TurnM() const { return TurnCm / 100.f; }
	int32 TurnSide() const { return TurnDir; }
	float GoalM() const { return GoalCm / 100.f; }
	bool GuideOnRoute() const { return bGuideOnRoute; }  // (off it, GoalM is as the crow flies)
	// the driving guide's k-th arrow, where it is (false: not shown)
	bool GuidePoint(int32 K, FVector& Out) const
	{
		if (!Arrows.IsValidIndex(K) || !Arrows[K]->IsVisible())
		{
			return false;
		}
		Out = Arrows[K]->GetComponentLocation();
		return true;
	}
private:
	float DrivenSteer = 0.f;
	void Animate(float DeltaSeconds);  // the wheels, the lamps
	void PlaceChargers();
	TMap<FIntPoint, TArray<FVector4f>> LaneAt;  // 50 m cells: the lanes every 5 m (x, y, z, heading), for the chargers
};
