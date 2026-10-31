#pragma once

#include "CoreMinimal.h"
#include "GameFramework/DefaultPawn.h"
#include "GameFramework/GameModeBase.h"
#include "ElectroGameMode.generated.h"

// The free-flying camera (WASD, mouse, E/Q up and down): ADefaultPawn without its sphere. The sphere is hidden from
// its owner but stayed in Lumen's scene: a dark dome in the sea's reflection under the camera.
// Speed for a city: 40 m/s, the mouse wheel or + and - step it (x1.5 a step, 5-2,000 m/s), Shift holds it at five
// times; higher up it goes faster by itself (x1 under 100 m, x10 at 1 km, up to x30). V: a bird's-eye view 800 m over
// the place, looking down; V again goes back. M: the 2D map (AElectroHUD). F: walking, eyes 1.65 m over the ground,
// 1.4 m/s (Shift runs, 5 m/s), up and down the streets, not through walls. The mouse turns at a third of the engine's
// rate ([ and ] change it). T and G move the time an hour on or back, N goes between day and night, P lets it run.
UCLASS()
class ELECTROWORLD_API AElectroFlyPawn : public ADefaultPawn
{
	GENERATED_BODY()

public:
	AElectroFlyPawn();
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void MoveForward(float Val) override;
	virtual void MoveRight(float Val) override;
	virtual void MoveUp_World(float Val) override;
	virtual void AddControllerYawInput(float Val) override { Super::AddControllerYawInput(Val * Look); }
	virtual void AddControllerPitchInput(float Val) override { Super::AddControllerPitchInput(Val * Look); }

private:
	void Faster();
	void Slower();
	void ToggleMap();
	void MapPress();
	void MapRelease();
	class AElectroHUD* Hud() const;
	void ShowSpeed() const;
	void BirdsEye();
	void BoostOn() { bBoost = true; }
	void BoostOff() { bBoost = false; }
	void HourOn() { StepTime(1.f); }
	void HourBack() { StepTime(-1.f); }
	void StepTime(float Hours);
	void RunTime();
	void DayOrNight();
	void ToggleWalk();
	void LookSlower();
	void LookFaster();
	void Say(int32 Key, const FString& Text) const;
	bool Ground(const FVector& At, float& Z) const;

	float Speed = 4000.f;  // cm/s
	bool bBoost = false;
	bool bAbove = false;  // in the bird's-eye view
	FVector Before;  // where V was pressed
	FRotator BeforeRot;
	bool bWalk = false;
	float Look = .35f;  // the mouse's turn rate against the engine's
};

// The world's game mode: for now the free-flying camera.
UCLASS()
class ELECTROWORLD_API AElectroGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AElectroGameMode();
};
