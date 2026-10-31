#include "ElectroGameMode.h"
#include "Components/InputComponent.h"
#include "Components/StaticMeshComponent.h"
#include "GameFramework/FloatingPawnMovement.h"
#include "ElectroHUD.h"
#include "ElectroStreet.h"
#include "EngineUtils.h"
#include "Engine/Engine.h"
#include "GameFramework/PlayerController.h"

AElectroFlyPawn::AElectroFlyPawn()
{
	PrimaryActorTick.bCanEverTick = true;
	if (UStaticMeshComponent* Mesh = GetMeshComponent())
	{
		Mesh->SetVisibility(false);
		Mesh->SetCastShadow(false);
		Mesh->bAffectDistanceFieldLighting = false;
	}
}

void AElectroFlyPawn::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	PlayerInputComponent->BindKey(EKeys::MouseScrollUp, IE_Pressed, this, &AElectroFlyPawn::Faster);
	PlayerInputComponent->BindKey(EKeys::MouseScrollDown, IE_Pressed, this, &AElectroFlyPawn::Slower);
	PlayerInputComponent->BindKey(EKeys::LeftShift, IE_Pressed, this, &AElectroFlyPawn::BoostOn);
	PlayerInputComponent->BindKey(EKeys::LeftShift, IE_Released, this, &AElectroFlyPawn::BoostOff);
	PlayerInputComponent->BindKey(EKeys::T, IE_Pressed, this, &AElectroFlyPawn::HourOn);
	PlayerInputComponent->BindKey(EKeys::G, IE_Pressed, this, &AElectroFlyPawn::HourBack);
	PlayerInputComponent->BindKey(EKeys::P, IE_Pressed, this, &AElectroFlyPawn::RunTime);
	PlayerInputComponent->BindKey(EKeys::Add, IE_Pressed, this, &AElectroFlyPawn::Faster);
	PlayerInputComponent->BindKey(EKeys::Equals, IE_Pressed, this, &AElectroFlyPawn::Faster);
	PlayerInputComponent->BindKey(EKeys::Subtract, IE_Pressed, this, &AElectroFlyPawn::Slower);
	PlayerInputComponent->BindKey(EKeys::Hyphen, IE_Pressed, this, &AElectroFlyPawn::Slower);
	PlayerInputComponent->BindKey(EKeys::V, IE_Pressed, this, &AElectroFlyPawn::BirdsEye);
	PlayerInputComponent->BindKey(EKeys::M, IE_Pressed, this, &AElectroFlyPawn::ToggleMap);
	PlayerInputComponent->BindKey(EKeys::LeftMouseButton, IE_Pressed, this, &AElectroFlyPawn::MapPress);
	PlayerInputComponent->BindKey(EKeys::LeftMouseButton, IE_Released, this, &AElectroFlyPawn::MapRelease);
}

AElectroHUD* AElectroFlyPawn::Hud() const
{
	const APlayerController* PC = Cast<APlayerController>(GetController());
	return PC ? Cast<AElectroHUD>(PC->GetHUD()) : nullptr;
}

void AElectroFlyPawn::Faster()  // the wheel: the map's zoom while it is open, else the speed
{
	if (AElectroHUD* H = Hud(); H && H->IsMapOpen())
	{
		H->Zoom(1.f);
		return;
	}
	Speed = FMath::Min(Speed * 1.5f, 200000.f);
	ShowSpeed();
}

void AElectroFlyPawn::Slower()
{
	if (AElectroHUD* H = Hud(); H && H->IsMapOpen())
	{
		H->Zoom(-1.f);
		return;
	}
	Speed = FMath::Max(Speed / 1.5f, 500.f);
	ShowSpeed();
}

void AElectroFlyPawn::ToggleMap()
{
	if (AElectroHUD* H = Hud())
	{
		H->ToggleMap();
	}
}

void AElectroFlyPawn::MapPress()
{
	if (AElectroHUD* H = Hud())
	{
		H->Press();
	}
}

void AElectroFlyPawn::MapRelease()
{
	if (AElectroHUD* H = Hud())
	{
		H->Release();
	}
}

void AElectroFlyPawn::ShowSpeed() const
{
	if (GEngine)
	{
		GEngine->AddOnScreenDebugMessage(1, 2.f, FColor::White, FString::Printf(TEXT("Hız: %.0f m/sn (Shift: x5; yükseldikçe artar)"), Speed / 100.f));
	}
}

void AElectroFlyPawn::BirdsEye()
{
	APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC)
	{
		return;
	}
	if (!bAbove)
	{
		Before = GetActorLocation();
		BeforeRot = PC->GetControlRotation();
		SetActorLocation(FVector(Before.X, Before.Y, Before.Z + 80000.f) - BeforeRot.Vector().GetSafeNormal2D() * 50000.f);  // back a little, to see the place
		PC->SetControlRotation(FRotator(-55.f, BeforeRot.Yaw, 0.f));
	}
	else
	{
		SetActorLocation(Before);
		PC->SetControlRotation(BeforeRot);
	}
	bAbove = !bAbove;
	if (GEngine)
	{
		GEngine->AddOnScreenDebugMessage(2, 2.f, FColor::White, bAbove ? TEXT("Kuşbakışı (V: geri dön)") : TEXT("Yere dönüldü"));
	}
}

void AElectroFlyPawn::StepTime(float Hours)
{
	for (TActorIterator<AElectroDayNight> It(GetWorld()); It; ++It)
	{
		It->Step(Hours);
	}
}

void AElectroFlyPawn::RunTime()
{
	for (TActorIterator<AElectroDayNight> It(GetWorld()); It; ++It)
	{
		It->ToggleRun();
	}
}

void AElectroFlyPawn::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (UFloatingPawnMovement* Move = Cast<UFloatingPawnMovement>(GetMovementComponent()))
	{
		const float Height = FMath::Clamp(GetActorLocation().Z / 10000.f, 1.f, 30.f);  // x1 under 100 m, x10 at 1 km
		const float V = Speed * (bBoost ? 5.f : 1.f) * Height;
		Move->MaxSpeed = V;
		Move->Acceleration = V * 4.f;  // up to speed in a quarter second, stops as quickly
		Move->Deceleration = V * 8.f;
	}
}

AElectroGameMode::AElectroGameMode()
{
	DefaultPawnClass = AElectroFlyPawn::StaticClass();
	HUDClass = AElectroHUD::StaticClass();
}
