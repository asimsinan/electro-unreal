#include "AutoShotSubsystem.h"
#include "ElectroWorld.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/Pawn.h"
#include "Engine/Engine.h"
#include "Engine/SceneCapture2D.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Camera/PlayerCameraManager.h"
#include "ImageUtils.h"
#include "ImageCore.h"
#include "RenderingThread.h"
#include "HighResScreenshot.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "UnrealClient.h"

bool UAutoShotSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	FString Path;
	return FParse::Value(FCommandLine::Get(), TEXT("-AutoShot="), Path) && Super::ShouldCreateSubsystem(Outer);
}

bool UAutoShotSubsystem::IsTickable() const
{
	const UWorld* World = GetWorld();
	return World && World->IsGameWorld();
}

void UAutoShotSubsystem::Tick(float DeltaTime)
{
	Elapsed += DeltaTime;
	UWorld* World = GetWorld();
	APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	FString Cam;
	// held there every frame with the player's look and move input off: the mouse over the window would turn it
	if (PC && PC->GetPawn() && FParse::Value(FCommandLine::Get(), TEXT("-AutoShotCam="), Cam, false))
	{
		TArray<FString> V;
		Cam.ParseIntoArray(V, TEXT(","));
		if (V.Num() == 5)
		{
			const FVector L(FCString::Atod(*V[0]), FCString::Atod(*V[1]), FCString::Atod(*V[2]));
			const FRotator R(FCString::Atod(*V[3]), FCString::Atod(*V[4]), 0.0);
			PC->SetIgnoreLookInput(true);
			PC->SetIgnoreMoveInput(true);
			PC->GetPawn()->SetActorLocation(L);
			PC->SetControlRotation(R);
		}
		bPlaced = true;
	}
	float Delay = 8.f;
	FParse::Value(FCommandLine::Get(), TEXT("-AutoShotDelay="), Delay);
	FString Path;
	FParse::Value(FCommandLine::Get(), TEXT("-AutoShot="), Path, false);
	if (!bShot && Elapsed > Delay && PC)
	{
		// the high-resolution shot renders the frame again into the file (the window's own frame is not readable here)
		PC->ConsoleCommand(FString::Printf(TEXT("HighResShot 1 filename=%s"), *Path));
		UE_LOG(LogElectro, Display, TEXT("AutoShot: %s pawn %s camera %s %s"), *Path, PC->GetPawn() ? *PC->GetPawn()->GetClass()->GetName() : TEXT("none"), *PC->PlayerCameraManager->GetCameraLocation().ToString(), *PC->PlayerCameraManager->GetCameraRotation().ToString());
		bShot = true;
	}
	if (bShot && Elapsed > Delay + 3.f)
	{
		FGenericPlatformMisc::RequestExit(false);
	}
}
