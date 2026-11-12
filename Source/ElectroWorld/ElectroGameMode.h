#pragma once

#include "CoreMinimal.h"
#include "GameFramework/DefaultPawn.h"
#include "GameFramework/GameModeBase.h"
#include "ElectroGameMode.generated.h"

// The free-flying camera (WASD, mouse, E/Q up and down): ADefaultPawn without its sphere. The sphere is hidden from
// its owner but stayed in Lumen's scene: a dark dome in the sea's reflection under the camera.
// Speed for a city: 40 m/s, the mouse wheel or + and - step it (x1.5 a step, 5-2,000 m/s), Shift holds it at five
// times (twice quickly: held until twice again); higher up it goes faster by itself (x1 under 100 m, x10 at 1 km, up to x30). V: a bird's-eye view 800 m over
// the place, looking down; V again goes back. M: the 2D map (AElectroHUD). F: walking, eyes 1.65 m over the ground,
// 1.4 m/s (Shift runs, 5 m/s), up and down the streets, not through walls; seen from behind (third person, the
// player's body walking, running or standing) or through the eyes, C between the two. The mouse turns at a third of the engine's
// rate ([ and ] change it). T and G move the time an hour on or back, N goes between day and night, P lets it run.
// The fleet (AElectroFleet): Space plays or stops it, comma and full stop slow or speed it, R starts the day again,
// Tab follows the next vehicle from behind and above (after the last, free again). K takes the wheel of the vehicle
// followed or the nearest within 30 m (W A S D: throttle, brake and reverse, steering; the camera behind it), K again
// gets out on foot and the vehicle goes back to its timetable. Driving, the camera is behind and above the van as in a
// driving game: the mouse turns it round the van (back behind it by itself after a moment), the wheel brings it
// nearer or farther. Esc twice quits (once closes the map).
UCLASS()
class ELECTROWORLD_API AElectroFlyPawn : public ADefaultPawn
{
	GENERATED_BODY()

public:
	AElectroFlyPawn();
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void BeginPlay() override;
	virtual void MoveForward(float Val) override;
	virtual void MoveRight(float Val) override;
	virtual void MoveUp_World(float Val) override;
	// the arrow keys turn the camera (ADefaultPawn's turn and look-up rates): driving, they steer and throttle instead
	virtual void TurnAtRate(float Rate) override { if (DriveVi < 0) Super::TurnAtRate(Rate); }
	virtual void LookUpAtRate(float Rate) override { if (DriveVi < 0) Super::LookUpAtRate(Rate); }
	virtual void AddControllerYawInput(float Val) override { Super::AddControllerYawInput(Val * Look * (bWalk || DriveVi >= 0 ? 1.f : FlyYaw)); if (Val != 0.f) LookedAt = GetWorld()->GetTimeSeconds(); }
	virtual void AddControllerPitchInput(float Val) override { Super::AddControllerPitchInput(Val * Look); if (Val != 0.f) LookedAt = GetWorld()->GetTimeSeconds(); }
	// the map's "Buraya git" (AElectroHUD): the street nearest a place within 500 m, its surface under the eyes (as F
	// walks down to); and the arrival there: on foot on that street (else flying 200 m over the place), turning from north to along the street,
	// the camera starting straight down from Height cm over the player (the 2D map's scale where it hands over) and
	// coming down in 3.2 s to behind the shoulders, the body standing there
	bool StreetNear(const FVector2D& At, FVector& Out, float* OutYaw = nullptr) const;  // OutYaw: along the street, the way nearer north
	void ArriveAt(const FVector& Target, float Height, bool bOnFoot, float Yaw = -90.f);
	bool IsArriving() const { return ArriveT0 >= 0.f; }

private:
	void Faster();
	void Slower();
	void ToggleMap();
	void MapSearch();  // U78: S with the map open: the search
	void ToggleHelp();
	void FleetPlay();
	void FleetFaster();
	void FleetSlower();
	void FleetRestart();
	void FollowNext();
	class AElectroFleet* Fleet() const;
	void MapPress();
	void MapRelease();
	class AElectroHUD* Hud() const;
	void ShowSpeed() const;
	void BirdsEye();
	void BoostOn();
	void BoostOff() { bBoost = false; }
	void HourOn() { StepTime(1.f); }
	void HourBack() { StepTime(-1.f); }
	void StepTime(float Hours);
	void RunTime();
	void DayOrNight();
	void ToggleWalk();
	void ToggleView();
	void UpdateView();
	void LookSlower();
	void LookFaster();
	void Say(int32 Key, const FString& Text) const;
	void ToggleDrive();
	void DriveTick(float Dt);
	bool Ground(const FVector& At, float& Z) const;

	float Speed = 4000.f;  // cm/s
	bool bBoost = false;
	bool bRunLock = false;  // Shift twice: running (or flying fast) until Shift twice again
	float LastShift = -1.f;
	bool bAbove = false;  // in the bird's-eye view
	FVector Before;  // where V was pressed
	FRotator BeforeRot;
	bool bWalk = false;
	int32 FollowVi = -1;  // following a vehicle of the fleet (Tab), -1 not
	int32 DriveVi = -1;  // at the wheel of a vehicle of the fleet (K), -1 not
	FVector DrivePos = FVector::ZeroVector;  // its ground point (the mesh's origin), heading, speed (cm/s), wheel angle
	float DriveYaw = 0.f, DriveSpeed = 0.f, Wheel = 0.f;
	float DriveDist = 650.f;  // the driving camera's distance behind (the wheel: 4.5-11 m)
	float LookedAt = -10.f;  // when the mouse last moved (driving: the camera goes back behind after 1.5 s)
	float EscAt = -10.f;  // Esc pressed: again within 2 s quits
	void Escape();
	void FrontView();  // walking: the camera round to the front, the face in view (B; again: back behind)
	bool bCockpit = false;  // driving from the driver's seat (C), else from behind
	UPROPERTY() TObjectPtr<class UStaticMeshComponent> Dash;  // the cab seen from the seat: the dashboard and the steering wheel
	UPROPERTY() TObjectPtr<class UStaticMeshComponent> SteeringWheel;
	void Cockpit(bool bOn);
	// the instrument screen in the cab drawn live (the gear, the speed, the battery and its range, charging): a render
	// target in the screen's material (import_cab.py: "Screen"), drawn again five times a second
	UPROPERTY() TObjectPtr<class UTextureRenderTarget2D> ClusterRT;
	UPROPERTY() TObjectPtr<class UTextureRenderTarget2D> NavRT;  // the navigation screen's picture (DrawNav)
	UPROPERTY() TObjectPtr<class USceneCaptureComponent2D> MirrorCap[2];  // U62.15: the mirrors' views back, taken in turn
	UPROPERTY() TObjectPtr<class UTextureRenderTarget2D> MirrorRT[2];
	int32 MirrorTurn = 0;
	UPROPERTY() TObjectPtr<class UMaterialInterface> PodMat;
	UPROPERTY() TObjectPtr<class UStaticMeshComponent> CabComp;  // U62.17: the van's own cab (Fleet's CabMesh), from the seat  // U62: the driven van's exterior mirror pods' own, hidden from the seat
	void DrawNav();
	float ClusterAt = 0.f;
	void DrawCluster(float Soc, bool bCharging);
	bool bFlatSaid = false;  // the battery empty: said once
	float Lean = 0.f, Sway = 0.f;  // the body's pitch on the springs (accelerating, braking) and roll in a turn, degrees
	float Throttle = 0.f, Steer = 0.f;  // W/S and D/A this frame
	// U62.5: the electric van's sound while driving: the motor's whine (its pitch the speed, louder pulling or braking on
	// the motor) and the road's roar (louder with the speed); two loops, not spatialised
	UPROPERTY() TObjectPtr<class UAudioComponent> MotorComp;
	UPROPERTY() TObjectPtr<class UAudioComponent> RoadComp;
	float MotorVol = 0.f, MotorPitch = .5f, RoadVol = 0.f, SoundLogAt = 0.f, Load = 0.f;
	void DriveSound(float Dt, float Acc);
	void DriveSoundOff();
	FVector LastGood = FVector::ZeroVector;  // walking: the last place with ground under it
	bool bThird = true;  // walking: from behind
	float FaceYaw = 0.f;  // the body's heading
	void Ride();  // U81.7, E: on the tram beside one (walking), off again
	int32 RideBoat = -1;  // the Boats actor's tram ridden, -1 none
	FVector RideLocal = FVector::ZeroVector;  // the eyes in the tram's own frame (cm): walking along its aisle
	FVector RideSet = FVector::ZeroVector;  // where the eyes were put last (this frame's walking is measured from it)
	float RideYaw = 0.f;  // the tram's heading last frame (it turns round at each end of the line)
	bool bRideThird = true;  // the camera before boarding (on board: through the eyes)
	int32 Gait = -1;  // the animation playing: 0 idle, 1 walk, 2 run
	UPROPERTY() TObjectPtr<class USpringArmComponent> Arm;
	UPROPERTY() TObjectPtr<class UCameraComponent> Cam;
	UPROPERTY() TObjectPtr<class USkeletalMeshComponent> Body;
	UPROPERTY() TObjectPtr<class UAnimationAsset> Anims[3];
	UPROPERTY() TObjectPtr<AActor> Person;  // the MetaHuman worn over Body (which then only carries it), when built
	UPROPERTY() TObjectPtr<class USkeletalMeshComponent> Skin;  // what plays the idle, walk and run: Body or the MetaHuman's
	UPROPERTY() TArray<TObjectPtr<class UStaticMeshComponent>> Shoes;  // the MetaHuman's trainers, on its foot bones
	bool bShown = false;
	void Show(bool bOn);
	float Look = .35f;  // the mouse's turn rate against the engine's
	float FlyYaw = .5f;  // flying, the mouse turns left and right at half the rate (the engine's yaw scale is 2.5 against the pitch's 1.75, and from the air the whole city sweeps by)
	float ArriveT0 = -1.f;  // the arrival from the map: when it began (real seconds), -1 none
	float ArriveFrom = 0.f, ArriveTo = 0.f;  // its camera's distance from the player at the start and at the end (cm)
	float ArriveYaw = -90.f;  // the heading it ends on (it starts north up, as the map)
};

// The world's game mode: the fly / walk camera, the map HUD. The player always starts at the level's PlayerStart
// (İstiklal at Taksim): the engine's rating turned it down when the pawn's sphere touched a tree or a lamp there and
// put the player at the map's origin, under the sea in the Golden Horn.
UCLASS()
class ELECTROWORLD_API AElectroGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AElectroGameMode();
	virtual AActor* ChoosePlayerStart_Implementation(AController* Player) override;
};
