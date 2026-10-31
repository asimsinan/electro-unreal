#pragma once

#include "CoreMinimal.h"
#include "GameFramework/DefaultPawn.h"
#include "GameFramework/GameModeBase.h"
#include "ElectroGameMode.generated.h"

// The free-flying camera (WASD, mouse, E/Q up and down): ADefaultPawn without its sphere. The sphere is hidden from
// its owner but stayed in Lumen's scene: a dark dome in the sea's reflection under the camera.
// Speed for a city: 40 m/s, the mouse wheel steps it (x1.5 a notch, 5-1,000 m/s), Shift holds it at five times.
UCLASS()
class ELECTROWORLD_API AElectroFlyPawn : public ADefaultPawn
{
	GENERATED_BODY()

public:
	AElectroFlyPawn();
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual void Tick(float DeltaSeconds) override;

private:
	void Faster() { Speed = FMath::Min(Speed * 1.5f, 100000.f); }
	void Slower() { Speed = FMath::Max(Speed / 1.5f, 500.f); }
	void BoostOn() { bBoost = true; }
	void BoostOff() { bBoost = false; }

	float Speed = 4000.f;  // cm/s
	bool bBoost = false;
};

// The world's game mode: for now the free-flying camera.
UCLASS()
class ELECTROWORLD_API AElectroGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AElectroGameMode();
};
