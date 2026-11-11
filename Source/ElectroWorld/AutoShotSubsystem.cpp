#include "AutoShotSubsystem.h"
#include "HAL/PlatformApplicationMisc.h"
#include "Engine/GameViewportClient.h"
#include "UnrealClient.h"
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
#include "UnrealEngine.h"
#include "GameFramework/HUD.h"
#include "RHI.h"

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
	// the frame's cost every 2 s (frames, game / render / GPU ms): what a speed change is measured by
	Frames++;
	if (Elapsed - LastPerf >= 2.f)
	{
		if (const APlayerController* PC0 = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr; PC0 && PC0->PlayerCameraManager)
		{
			UE_LOG(LogElectro, Display, TEXT("Perf camera: %s"), *PC0->PlayerCameraManager->GetCameraLocation().ToString());
		}
		UE_LOG(LogElectro, Display, TEXT("Perf: t %.0f s, %.1f fps, game %.1f ms, render %.1f ms, GPU %.1f ms"), Elapsed, Frames / (Elapsed - LastPerf),
			FPlatformTime::ToMilliseconds(GGameThreadTime), FPlatformTime::ToMilliseconds(GRenderThreadTime), FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles()));
		Frames = 0;
		LastPerf = Elapsed;
	}
	UWorld* World = GetWorld();
	APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	FString Cam;
	// held there every frame with the player's look and move input off: the mouse over the window would turn it
	const bool bOnce = FParse::Param(FCommandLine::Get(), TEXT("AutoShotOnce"));  // placed for 2 s, then left alone
	if (PC && PC->GetPawn() && FParse::Value(FCommandLine::Get(), TEXT("-AutoShotCam="), Cam, false) && (!bOnce || Elapsed < 2.f))
	{
		TArray<FString> V;
		Cam.ParseIntoArray(V, TEXT(","));
		if (V.Num() == 5)
		{
			FVector L(FCString::Atod(*V[0]), FCString::Atod(*V[1]), FCString::Atod(*V[2]));
			FString Move;  // -AutoShotMove="vx,vy,vz": the camera flies from there at that speed (cm/s), for timing in motion
			if (FParse::Value(FCommandLine::Get(), TEXT("-AutoShotMove="), Move, false))
			{
				TArray<FString> M;
				Move.ParseIntoArray(M, TEXT(","));
				if (M.Num() == 3)
				{
					L += FVector(FCString::Atod(*M[0]), FCString::Atod(*M[1]), FCString::Atod(*M[2])) * Elapsed;
				}
			}
			const FRotator R(FCString::Atod(*V[3]), FCString::Atod(*V[4]), 0.0);
			PC->SetIgnoreLookInput(true);
			PC->SetIgnoreMoveInput(true);
			PC->GetPawn()->SetActorLocation(L);
			PC->SetControlRotation(R);
		}
		bPlaced = true;
	}
	else if (PC && bOnce && bPlaced)  // (left alone after the 2 s: the keys and the mouse free again, once)
	{
		static bool bFreed = false;
		if (!bFreed)
		{
			bFreed = true;
			PC->ResetIgnoreMoveInput();
			PC->ResetIgnoreLookInput();
		}
	}
	float Delay = 8.f;
	FParse::Value(FCommandLine::Get(), TEXT("-AutoShotDelay="), Delay);
	FString Path;
	FParse::Value(FCommandLine::Get(), TEXT("-AutoShot="), Path, false);
	if (!bShot && Elapsed > Delay && PC)
	{
		// the high-resolution shot renders the frame again into the file (the window's own frame is not readable here)
		if (FParse::Param(FCommandLine::Get(), TEXT("AutoShotProfile")))  // the GPU's passes into the log
		{
			PC->ConsoleCommand(TEXT("ProfileGPU"));
		}
		if (FParse::Param(FCommandLine::Get(), TEXT("AutoShotNoHUD")) && PC->GetHUD())  // a clean picture (the loading screen's)
		{
			PC->GetHUD()->bShowHUD = false;
		}
		int32 Mult = 1;
		FParse::Value(FCommandLine::Get(), TEXT("-AutoShotRes="), Mult);
		if (FParse::Param(FCommandLine::Get(), TEXT("AutoShotUI")))  // with the HUD (the minimap, the map)
		{
			FScreenshotRequest::RequestScreenshot(Path, true, false);
		}
		else
		{
			PC->ConsoleCommand(FString::Printf(TEXT("HighResShot %d filename=%s"), Mult, *Path));
		}
		if (GEngine && GEngine->GameViewport && GEngine->GameViewport->Viewport)  // (U69: the size the game really draws at)
		{
			const FIntPoint VS = GEngine->GameViewport->Viewport->GetSizeXY();
			static IConsoleVariable* SP = IConsoleManager::Get().FindConsoleVariable(TEXT("r.ScreenPercentage"));
			UE_LOG(LogElectro, Display, TEXT("AutoShot viewport %d x %d, high DPI %d, DPI scale %.2f, r.ScreenPercentage %.0f"), VS.X, VS.Y,
				FPlatformApplicationMisc::IsHighDPIModeEnabled() ? 1 : 0, FPlatformApplicationMisc::GetDPIScaleFactorAtPoint(0.f, 0.f), SP ? SP->GetFloat() : -1.f);
		}
		UE_LOG(LogElectro, Display, TEXT("AutoShot: %s pawn %s camera %s %s"), *Path, PC->GetPawn() ? *PC->GetPawn()->GetClass()->GetName() : TEXT("none"), *PC->PlayerCameraManager->GetCameraLocation().ToString(), *PC->PlayerCameraManager->GetCameraRotation().ToString());
		bShot = true;
	}
	if (bShot && Elapsed > Delay + 3.f)
	{
		FGenericPlatformMisc::RequestExit(false);
	}
}
