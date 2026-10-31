#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "AutoShotSubsystem.generated.h"

// Unattended checks: with -AutoShot=<file.png> on the command line a running game saves a screenshot after
// -AutoShotDelay=<s> seconds (default 8) and quits; -AutoShotCam="x,y,z,pitch,yaw" first places the camera there
// (centimetres, degrees). Without -AutoShot it does nothing.
UCLASS()
class ELECTROWORLD_API UAutoShotSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UAutoShotSubsystem, STATGROUP_Tickables); }
	virtual bool IsTickable() const override;

private:
	float Elapsed = 0.f;
	bool bShot = false;
	bool bPlaced = false;
	int32 Frames = 0;
	float LastPerf = 0.f;
};
