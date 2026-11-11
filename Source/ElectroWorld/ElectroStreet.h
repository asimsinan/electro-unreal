#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ElectroStreet.generated.h"

class UInstancedStaticMeshComponent;
class USkeletalMeshComponent;
class UStaticMeshComponent;
class UPointLightComponent;
class UMaterialParameterCollection;
class ADirectionalLight;
class ASkyLight;
class APostProcessVolume;
class AElectroInstances;
class USoundBase;

// A polyline in the world (cm) with its running length, from Content/Data/street.json (the city builder's lanes and walks).
struct FElectroPath
{
	TArray<FVector> P;
	TArray<float> Cum;
	float V = 0.f;  // lanes: the speed, cm/s; walks: how busy (1, 2, 4)
	float Length() const { return Cum.Num() ? Cum.Last() : 0.f; }
	void At(float S, FVector& Pos, FVector& Dir) const;
};

// Reads "lanes" or "walks" of Content/Data/street.json.
bool ElectroLoadPaths(const FString& Key, TArray<FElectroPath>& Out);

// U67: a vehicle's body on the ground, for the people (its middle, heading, half length and half width, cm)
struct FElectroBody
{
	FVector Mid = FVector::ZeroVector, Fwd = FVector::ForwardVector;
	float HalfLen = 230.f, HalfW = 100.f;
};

// U76: do two vehicles' bodies overlap on the ground (their boxes; Grow cm added to each half size of A)?
inline bool ElectroBodiesOverlap(const FElectroBody& A, const FElectroBody& B, float Grow = 0.f)
{
	if (FMath::Abs(A.Mid.Z - B.Mid.Z) > 250.f)  // (one on a bridge, one under it)
	{
		return false;
	}
	const FVector2D D(B.Mid.X - A.Mid.X, B.Mid.Y - A.Mid.Y);
	const FVector2D Af = FVector2D(A.Fwd.X, A.Fwd.Y).GetSafeNormal(), Bf = FVector2D(B.Fwd.X, B.Fwd.Y).GetSafeNormal();
	const FVector2D Ar(-Af.Y, Af.X), Br(-Bf.Y, Bf.X);
	const float Al = A.HalfLen + Grow, Aw = A.HalfW + Grow;
	for (const FVector2D& Ax : {Af, Ar, Bf, Br})  // (the separating axes of two rectangles)
	{
		const float Ra = Al * FMath::Abs(FVector2D::DotProduct(Af, Ax)) + Aw * FMath::Abs(FVector2D::DotProduct(Ar, Ax));
		const float Rb = B.HalfLen * FMath::Abs(FVector2D::DotProduct(Bf, Ax)) + B.HalfW * FMath::Abs(FVector2D::DotProduct(Br, Ax));
		if (FMath::Abs(FVector2D::DotProduct(D, Ax)) > Ra + Rb)
		{
			return false;
		}
	}
	return true;
}

// The moving traffic: cars along the right-hand lanes at the lane's speed, one instanced component per kind, all moved
// every frame. At a lane's end a car takes a lane starting within 12 m (not the way back), else starts again elsewhere.
// None on the lanes the fleet's vans drive (AElectroFleet::RouteCells). Nobody passes through anybody: a car waits
// for a car, a van, the player or someone walking in front of it (at a junction the one first in the list goes); a car
// never moves into another's body (their boxes tested), and one stuck on another for 8 s
// (out of sight, or 30 s) starts again somewhere else instead of driving through it (yürütücü 2026-11-05: "arabalar hala
// birbirinin içinden geçiyor").
UCLASS()
class ELECTROWORLD_API AElectroTraffic : public AActor
{
	GENERATED_BODY()

public:
	AElectroTraffic();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	// a car in the box ahead (From, Dir the way, Len and HalfWidth in cm): the vans stop for it
	bool Blocking(const FVector& From, const FVector& Dir, float Len, float HalfWidth) const;
	// how far to move a body at P (radius R, cm) to be clear of the cars
	FVector PushOut(const FVector& P, float R) const;
	// U67: the cars' bodies within R cm of P (for the people)
	void CarBodies(const FVector& P, float R, TArray<FElectroBody>& Out) const;

	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UStaticMesh>> Kinds;
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<float> Weights;  // how often each kind
	// U53.7: each kind's paint (none: the model's own), on the material slot PaintSlot: one model in several colours
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UMaterialInterface>> Paints;
	UPROPERTY(EditAnywhere, Category = "Electro") FName PaintSlot = TEXT("veh_carPaint");
	// U53.8: each kind's number plate (Turkish; the taxis' their own series), on the slot PlateSlot; the plate's material
	// picks one of its atlas' plates per car (PerInstanceRandom)
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UMaterialInterface>> Plates;
	UPROPERTY(EditAnywhere, Category = "Electro") FName PlateSlot = TEXT("veh_licensePlate");
	// and on every kind, by slot: City Sample's glass made opaque (Nanite, thousands of cars)
	UPROPERTY(EditAnywhere, Category = "Electro") TMap<FName, TObjectPtr<UMaterialInterface>> Overrides;
	UPROPERTY(EditAnywhere, Category = "Electro") float Spacing = 6000.f;  // cm of lane per car, on average
	UPROPERTY(EditAnywhere, Category = "Electro") int32 MaxCars = 3500;
	UPROPERTY(EditAnywhere, Category = "Electro") float CullDistance = 150000.f;  // cm: not drawn further away

private:
	// S: its middle along its lane; Mid, Fwd: where its middle is and the way it faces (Place: its model's origin is
	// its rear)
	struct FCar { int32 Lane = 0; float S = 0.f; int32 Kind = 0; int32 Index = 0; float Wait = 0.f; FVector Mid = FVector::ZeroVector, Fwd = FVector::ForwardVector; };
	void Place(FCar& C, FTransform& Out, const FVector& Cam) const;
	TArray<float> KindLen;  // each kind's length (cm)
	TArray<float> KindRear;  // where its rear is along its x (cm; 0: the origin at the rear, City Sample's cars: at the middle)
	TArray<float> KindLift;  // its wheels' bottom under its origin (cm; City Sample's: 5-20 cm): lifted by it (U53.8)
	TArray<float> KindHalfW;  // its half width (cm)
	void Body(int32 Lane, float S, int32 Kind, FVector& Mid, FVector& Fwd) const;  // its rear and front on the lane: its middle and heading, as Place
	bool Clear(int32 i, const FVector& Mid, const FVector& Fwd, bool bAheadOnly = true) const;  // car i's body there clear of the cars (ahead of it)
	TArray<FElectroBody> Trams;  // U81: the trams' bodies this frame: a car waits for the tram as for a car
	bool Respawn(int32 i, const FVector& Cam, const FVector& CamFwd, bool bCam);  // somewhere out of sight and clear
	FCollisionQueryParams GroundQ;  // the city's ground only: not the props, the vans, the people, the cars
	int32 NextLane(int32 Lane);
	void Spawn();  // the cars, on the first tick: the fleet's routes are known by then
	bool bSpawned = false;
	TArray<bool> OnRoute;  // lanes along a van's route: no traffic there
	TMap<FIntPoint, TArray<int32>> Grid;  // the cars by 10 m cell, this frame

	TArray<FElectroPath> Lanes;
	TArray<TArray<int32>> Next;
	TArray<FCar> Cars;
	// U60: the city's sound by the cars round the camera: the level's CitySound (the far hum) as loud as the cars within
	// 200 m, and city_busy (cars going by, horns) as loud as those within 60 m (none there: silent)
	void UpdateSound(const FVector& Cam, float Dt);
	UPROPERTY() TObjectPtr<class UAudioComponent> HumComp;
	UPROPERTY() TObjectPtr<class UAudioComponent> BusyComp;
	float HumVol = .2f, BusyVol = 0.f, SoundAt = -1.f, HumWant = .2f, BusyWant = 0.f;
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> Comps;
	TArray<TArray<FTransform>> Xf;
	FRandomStream Rng{1453};
};

// People walking the sidewalks and the pedestrian streets round the camera: skinned characters playing their walk,
// moved along the walks; who walks out of the circle starts again inside it. Hidden when the camera is high.
UCLASS()
class ELECTROWORLD_API AElectroCrowd : public AActor
{
	GENERATED_BODY()

public:
	AElectroCrowd();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	// someone walking in the box ahead of a vehicle (From its front, Dir the way it goes, Len and HalfWidth in cm)
	bool Blocking(const FVector& From, const FVector& Dir, float Len, float HalfWidth) const;
	// how far to move a body at P (radius R, cm) to be clear of the people walking
	FVector PushOut(const FVector& P, float R) const;
	// for checking (-CrowdAhead=N): N people on a walk across a van's way, 6 m ahead and on, 1 m apart
	void PutAhead(const FVector& At, const FVector& Dir, int32 N);
	// the van the player drives comes this way (From its rear, Dir the way it goes, Len and HalfWidth in cm): whoever is
	// in that strip gets out of it, stepping aside off its line, or, crossing it, hurrying on (or back) across. Called
	// every frame of the drive; it lapses a moment after the calls stop
	void Clear(const FVector& From, const FVector& Dir, float Len, float HalfWidth, int32 Id = 0);  // Id: whose strip (0 the driven van, 100 + n tram n)

	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<USkeletalMesh>> Bodies;
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UAnimationAsset>> WalkAnims;  // one per body
	UPROPERTY(EditAnywhere, Category = "Electro") int32 Count = 220;  // (360 walked like an army: in rows, close)
	UPROPERTY(EditAnywhere, Category = "Electro") float Radius = 12000.f;  // cm round the camera
	UPROPERTY(EditAnywhere, Category = "Electro") float MeshYaw = -90.f;  // the bodies' forward against +x (Quaternius' models face Unreal's +y: their eyes, measured)
	UPROPERTY(EditAnywhere, Category = "Electro") float AnimSpeed = 130.f;  // cm/s the walk animation covers at rate 1
	// MetaHumans (make_metahumans.py, set by import_metahumans.py) take the place of the people nearest the camera
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TSubclassOf<AActor>> MetaHumans;  // BP_MH_* classes
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<UAnimationAsset> MetaHumanWalk;  // the MetaHuman skeleton's walk loop
	UPROPERTY(EditAnywhere, Category = "Electro") int32 NearCount = 12;
	UPROPERTY(EditAnywhere, Category = "Electro") float NearRadius = 3500.f;  // cm
	UPROPERTY(EditAnywhere, Category = "Electro") float MetaHumanAnimSpeed = 150.f;  // cm/s the walk loop covers at rate 1
	// U57: the MetaHuman Crowd Sample's people (import_crowd.py; yürütücü 2026-11-05: "karakterler türk insan yapısına
	// uygun, farklı giysi, tipte, vücut tipinde olmalı"). With Faces set, Bodies are MetaHuman bodies and each person
	// gets the face going with theirs (following the body's head and neck), clothes fitted to their build (BodyBuild: 0
	// man, 1 heavy man, 2 woman, 3 heavy woman; Tops, Bottoms, Shoes: four meshes an item, one a build), recoloured
	// as Istanbul dresses in autumn, a hairstyle of their sex (HairCards, HairSex 0 men 1 women, the atlas
	// textures), some men a beard or a moustache, and skin a shade warmer or darker
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<USkeletalMesh>> Faces;
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<int32> BodyBuild;
	// (Chaos cloth assets, one a fit: drawn skinned on the body's pose, not simulated)
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UObject>> Tops;
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UObject>> Bottoms;
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UObject>> Shoes;
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UStaticMesh>> HairCards;
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<int32> HairSex;  // 0 men, 1 women, 2 a man's beard or moustache
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UTexture>> HairAttribute;  // "Coverage-Depth-Seed"
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UTexture>> HairTangent;  // "Tangent-CoordU"
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<UMaterialInterface> HairMaterial;  // MetaHumanCrowd's MI_Hair_Cards_Actor
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<USkeletalMesh>> HairRef;  // the grooms' own body (man, woman): where their head is
	// U57, our own people (make_crowd_mh.py, set by import_crowd.py; "bunlar zenci asyalı tipler avrupalı türk tipi yok"):
	// each body (Bodies, Faces) with its own clothes, the skeletal meshes fitted to it at assembly (PersonParts, PartOf:
	// the body's index), and from afar its hair and facial hair as their grooms' helmet meshes (PersonHair, its
	// material, HairOf); near the camera the very MetaHumans (MetaHumans, the same order), each walker becoming its own,
	// its clothes in the walker's colours
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<USkeletalMesh>> PersonParts;
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<int32> PartOf;
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UStaticMesh>> PersonHair;
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<TObjectPtr<UMaterialInterface>> PersonHairMaterial;
	UPROPERTY(EditAnywhere, Category = "Electro") TArray<int32> HairOf;

private:
	// Side: the walk's own offset (right of its line); Aside: the step out of others' way, eased; Dodge: which way
	struct FWalker
	{
		int32 Walk = 0; float S = 0.f; float Dir = 1.f; float V = 130.f; float Side = 0.f; float Aside = 0.f; float Dodge = 1.f;
		float Lift = 0.f, Want = 0.f, TraceIn = 0.f;  // the city's ground over or under the walk's line (traced now and then)
		// how far it may stand right and left of the walk's line: to a wall (35 cm short of it) or the kerb's edge, up to
		// 5 m (traced with the ground); where across that it keeps (-1 the left edge, 1 the right)
		float RoomR = 0.f, RoomL = 0.f, Frac = .4f;
		float FlipIn = 0.f;  // the side it steps to just changed (a wall there): not again for a while
		float TurnIn = 0.f;  // just turned back at the fleet's route: not again for a while (it stands instead)
		float OffNow = 0.f;  // where across its walk it is now (cm right of the line): follows where it may be at a walking pace
		bool bSnap = true;  // just placed: straight onto the ground
		// out of the driven van's way (Clear): for how long yet, the step aside it makes (cm, as Aside), or, crossing its
		// strip, the hurried pace across (cm/s, 0 not)
		float Flee = 0.f, FleeAside = 0.f, Rush = 0.f;
		float FleeSide = 1.f;  // which side of the van's line it gets to (+1 its right), chosen once
		// U62.9: its pace now (eased): the walk animation's rate, a near MetaHuman's stand when ~0; stuck on a scrap of
		// walk barred both ways (it had gone to and fro there, "olta atar gibi"): it stands, and starts elsewhere unseen
		float PaceNow = 0.f;
		bool bStuck = false;
		// U62.20, U62.21: getting out of the driven van's way: running (EscT s more, at Rush cm/s) along EscDir, facing it,
		// away from the van's line on its own side (never across it: they had run through the van); Yaw: where it faces,
		// turned towards where it goes at most 600 deg/s (no sideways slide, no snap round)
		float EscT = 0.f;
		FVector2f EscDir = FVector2f::ZeroVector;
		float Yaw = 0.f;
		bool bYaw = false;
		// U67: where it stood last frame and how fast it really moves (eased): its feet and its facing follow that, not
		// the walk's pace ("yayalar hareket ederken sürüklenmemeli"); an obstacle ahead (a prop, a vehicle): the step
		// round it (cm, right +) and for how long yet; when it last turned back (s ago: no turning back again soon)
		FVector LastAt = FVector::ZeroVector;
		FVector2f VelNow = FVector2f::ZeroVector;
		float SpeedNow = 0.f;
		float ObAside = 0.f, ObWant = 0.f, ObT = 0.f, ProbeIn = 0.f, ObDist = 1e9f;
		float LastDir = 1.f, LastFlip = -99.f;  // (-CrowdStats: when it last turned back)
		float SinceTurn = 99.f;
		bool bLast = false;
		TObjectPtr<USkeletalMeshComponent> Comp;
		int32 Body = 0;  // which of Bodies (U57: which MetaHuman)
		TArray<FLinearColor> Colours;  // U57: its clothes' two colours each, in PersonParts' order
	};
	// the strips people get out of (U81.10: several at once: the driven van, each tram), each kept 0.2 s after its last Clear
	struct FClearStrip { FVector From = FVector::ZeroVector, Dir = FVector::ForwardVector; float Len = 0.f, Half = 0.f, For = 0.f; int32 Id = 0; };
	TArray<FClearStrip> Strips;
	bool Respawn(FWalker& W, const FVector& Cam);
	static void TurnBack(FWalker& W);  // the other way along its walk, where it stands (its right is now its left)
	bool Wander(FWalker& W, const FVector& Cam);  // a walk of its own across an open paved place (a square, a forecourt)
	TSet<FIntPoint> Roads;  // 5 m cells the traffic lanes cross: no wandering there
	TMap<FIntPoint, TArray<FVector4f>> LaneSegs;  // 10 m cells: the traffic lanes' stretches crossing them (x0, y0, x1, y1)
	bool OnRoad(const FVector& P, float Reach = 230.f) const;  // within 2.3 m of a traffic lane: the roadway, where nobody walks
	int32 OpenFirst = 0;  // Walks from here on: the wanderers' own (OpenSlots of them, reused)
	static constexpr int32 OpenSlots = 64;
	void Place(FWalker& W);
	void Vary(USkeletalMeshComponent* Comp);
	void Dress57(FWalker& W, int32 Body);  // U57: face, clothes, hair onto a MetaHuman body
	void Dress(float Dt);  // the MetaHumans onto the nearest walkers

	struct FNear { TObjectPtr<AActor> Actor; TObjectPtr<USkeletalMeshComponent> Body; int32 Who = -1; int32 Class = -1; TArray<TObjectPtr<UMaterialInstanceDynamic>> Cloth; int32 Anim = 1; };
	UPROPERTY() TObjectPtr<UAnimationAsset> MetaHumanIdle;  // U62.9: MetaHuman Creator's standing loop, for those who stop
	UPROPERTY() TObjectPtr<UAnimationAsset> MetaHumanRun;  // U62.20: and its run, for those getting out of the van's way
	TArray<FNear> Near;
	float DressIn = 0.f;
	FVector CamAt = FVector::ZeroVector;

	TArray<FElectroPath> Walks;
	TMap<FIntPoint, TArray<FVector2f>> Grid;  // 100 m cells: (walk, distance) samples, busier walks more often
	TArray<FWalker> People;
	bool bHidden = false;
	float StepDt = 0.f;
	FCollisionQueryParams GroundQ;  // the city's triangles only: not the props, the cars, the people
	FCollisionQueryParams WallQ;  // U67: the city and its props (benches, bins, bollards, parked cars): what a walker keeps off
	TArray<FElectroBody> NearBodies;  // U67: the vehicles near the camera this frame (the fleet's vans, the traffic's cars)
	bool bOldWalk = false;  // -CrowdOld: as before U67 (for the comparison)
	void Constrain(FWalker& W, const FVector& Pos, const FVector& Dir, FVector& At);  // U67: out of the vehicles
	void Stats(float Dt);  // U67, -CrowdStats: overlaps, sliding and turning back, logged every 10 s
	FRandomStream Rng{1923};
};

USTRUCT(BlueprintType)
struct FElectroBoatRoute
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere) TObjectPtr<UStaticMesh> Mesh;
	UPROPERTY(EditAnywhere) TArray<FVector> Points;  // cm, at the waterline
	UPROPERTY(EditAnywhere) float Speed = 700.f;  // cm/s; 0: moored, rocking
	UPROPERTY(EditAnywhere) float Dwell = 90.f;  // s at each end (a shuttle)
	UPROPERTY(EditAnywhere) int32 Count = 1;  // boats on the route, spread over its cycle
	UPROPERTY(EditAnywhere) bool bShuttle = true;  // back and forth; else from the first point to the last, again
	UPROPERTY(EditAnywhere) bool bRock = true;  // on the waves (not the tram on İstiklal, which runs here too)
	UPROPERTY(EditAnywhere) bool bFollowZ = false;  // heights from the points (the tram's street), else the first point's
};

// The boats: Şehir Hatları's ferries between the piers, freighters through the Bosphorus, fishing boats; rocking on
// the waves (U63: no ferry horn, "doooot"). Also the Taksim-Tünel tram (a shuttle on land, not rocking).
UCLASS()
class ELECTROWORLD_API AElectroBoats : public AActor
{
	GENERATED_BODY()

public:
	AElectroBoats();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(EditAnywhere, Category = "Electro") TArray<FElectroBoatRoute> Routes;

	// U81.7, riding the tram (E): the tram (a route on land) whose body is nearest At within Reach cm, -1 none; its mesh
	int32 TramNear(const FVector& At, float Reach) const;
	const UStaticMeshComponent* BoatComp(int32 i) const { return Boats.IsValidIndex(i) ? Boats[i].Comp.Get() : nullptr; }
	void TramBodies(const FVector& P, float R, TArray<FElectroBody>& Out) const;  // the trams' bodies within R cm (the walkers keep off them)

private:
	struct FBoat { int32 Route = 0; float Phase = 0.f; bool bWasMoored = true; float BellIn = 0.f; TObjectPtr<UStaticMeshComponent> Comp; };
	// U81.8: the tram's bell (Import/sound/tram_bell.wav): twice as it leaves a stop, and now and then on the way, for
	// the people on the street; heard to about 60 m
	UPROPERTY() TObjectPtr<USoundBase> Bell;
	UPROPERTY() TObjectPtr<class USoundAttenuation> BellFade;
	FRandomStream BellRng{1914};
	TWeakObjectPtr<class AElectroCrowd> CrowdRef;
	void MeasureRails();  // U81.10, -RailGround: the street's surface under each rail sample (Import/istiklal/rail_samples.json)
	TArray<FBoat> Boats;
	TArray<TArray<float>> Cum;
	float Time = 0.f;
};

// The time of day: the sun's place for Istanbul at the end of October (41° N, UTC+3), the night's share for the
// materials (MPC "Night": lit windows, lamps), the exposure from day to night, street lamps lit round the camera.
// Keys (the fly camera): T an hour on, G an hour back, N day or night, P lets the time run (a day in 4 minutes).
UCLASS()
class ELECTROWORLD_API AElectroDayNight : public AActor
{
	GENERATED_BODY()

public:
	AElectroDayNight();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	void Step(float Hours) { Hour = FMath::Fmod(Hour + Hours + 24.f, 24.f); Apply(); }
	void ToggleRun() { DayMinutes = DayMinutes > 0.f ? 0.f : 4.f; }
	bool IsRunning() const { return DayMinutes > 0.f; }
	float NightNow() const { return Night; }  // 0 by day, 1 at night
	void CabAt(const FVector& Eye, float Dt);  // U75: the driven cab in the sun or in shade (MPC CabShade)
	void SetHour(float H)  // from the fleet's clock: applied when it moved over half a minute
	{
		H = FMath::Fmod(H + 24.f, 24.f);
		if (FMath::Abs(H - Hour) > 1.f / 120.f)
		{
			Hour = H;
			DayMinutes = 0.f;
			Apply();
		}
	}

	UPROPERTY(EditAnywhere, Category = "Electro") float Hour = 10.5f;
	UPROPERTY(EditAnywhere, Category = "Electro") float DayMinutes = 0.f;  // real minutes for 24 hours; 0: the time stands
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<ADirectionalLight> Sun;
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<ASkyLight> Sky;
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<APostProcessVolume> Post;
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<UMaterialParameterCollection> Params;
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<AElectroInstances> Props;
	UPROPERTY(EditAnywhere, Category = "Electro") TObjectPtr<UStaticMesh> LampMesh;
	UPROPERTY(EditAnywhere, Category = "Electro") int32 LampLights = 48;

private:
	void Apply();
	void PlaceLamps();

	TArray<FVector> LampHeads;
	TArray<TObjectPtr<UPointLightComponent>> Lights;
	UPROPERTY() TObjectPtr<class UDirectionalLightComponent> Moon;
	float Night = 0.f;
	float CabShade = 1.f, CabShadeTo = 0.f, CabTraceAt = 0.f;  // (CabShadeTo 0: the first ray is logged)
	float LampTimer = 0.f;
};
