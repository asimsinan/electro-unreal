#include "ElectroGameMode.h"
#include "Components/InputComponent.h"
#include "Components/StaticMeshComponent.h"
#include "GameFramework/FloatingPawnMovement.h"
#include "ElectroHUD.h"
#include "ElectroStreet.h"
#include "EngineUtils.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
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
	PlayerInputComponent->BindKey(EKeys::N, IE_Pressed, this, &AElectroFlyPawn::DayOrNight);
	PlayerInputComponent->BindKey(EKeys::F, IE_Pressed, this, &AElectroFlyPawn::ToggleWalk);
	PlayerInputComponent->BindKey(EKeys::LeftBracket, IE_Pressed, this, &AElectroFlyPawn::LookSlower);
	PlayerInputComponent->BindKey(EKeys::RightBracket, IE_Pressed, this, &AElectroFlyPawn::LookFaster);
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
		Say(3, It->IsRunning() ? TEXT("Zaman akıyor: bir gün 4 dakikada (P: durdur)") : TEXT("Zaman durdu"));
	}
}

void AElectroFlyPawn::DayOrNight()
{
	for (TActorIterator<AElectroDayNight> It(GetWorld()); It; ++It)
	{
		const bool bNight = It->Hour < 7.f || It->Hour > 18.5f;
		It->Step((bNight ? 10.5f : 21.f) - It->Hour);
		Say(3, bNight ? TEXT("Gündüz (N: gece)") : TEXT("Gece (N: gündüz)"));
	}
}

void AElectroFlyPawn::Say(int32 Key, const FString& Text) const
{
	if (GEngine)
	{
		GEngine->AddOnScreenDebugMessage(Key, 2.5f, FColor::White, Text);
	}
}

void AElectroFlyPawn::LookSlower()
{
	Look = FMath::Max(Look / 1.25f, .05f);
	Say(4, FString::Printf(TEXT("Fare hassasiyeti: %.2f ([ ve ])"), Look));
}

void AElectroFlyPawn::LookFaster()
{
	Look = FMath::Min(Look * 1.25f, 2.f);
	Say(4, FString::Printf(TEXT("Fare hassasiyeti: %.2f ([ ve ])"), Look));
}

bool AElectroFlyPawn::Ground(const FVector& At, float& Z) const
{
	// the street, sidewalk or floor under a place: the first surface down from 3 m over it (the city's meshes, traced
	// against their own triangles)
	FHitResult Hit;
	FCollisionQueryParams Q(TEXT("ElectroGround"), true, this);
	if (GetWorld()->LineTraceSingleByChannel(Hit, At + FVector(0, 0, 300.f), At - FVector(0, 0, 100000.f), ECC_Visibility, Q))
	{
		Z = Hit.ImpactPoint.Z;
		return true;
	}
	return false;
}

void AElectroFlyPawn::ToggleWalk()
{
	if (!bWalk)
	{
		float Z;
		if (!Ground(GetActorLocation() - FVector(0, 0, 0.f), Z) && !Ground(GetActorLocation() + FVector(0, 0, 200000.f), Z))
		{
			Say(3, TEXT("Burada yer bulunamadı"));
			return;
		}
		SetActorLocation(FVector(GetActorLocation().X, GetActorLocation().Y, Z + 165.f));
		bWalk = true;
		bAbove = false;
		Say(3, TEXT("Yürüme: W A S D, Shift koş (F: uçuşa dön)"));
	}
	else
	{
		bWalk = false;
		Say(3, TEXT("Uçuş (F: yürü)"));
	}
}

void AElectroFlyPawn::MoveForward(float Val)
{
	if (!bWalk)
	{
		Super::MoveForward(Val);
		return;
	}
	if (Val != 0.f && Controller)  // on the ground: along the heading, not into the ground where the eyes look
	{
		AddMovementInput(FRotator(0.f, Controller->GetControlRotation().Yaw, 0.f).Vector(), Val);
	}
}

void AElectroFlyPawn::MoveRight(float Val)
{
	if (!bWalk)
	{
		Super::MoveRight(Val);
		return;
	}
	if (Val != 0.f && Controller)
	{
		AddMovementInput(FRotationMatrix(FRotator(0.f, Controller->GetControlRotation().Yaw, 0.f)).GetScaledAxis(EAxis::Y), Val);
	}
}

void AElectroFlyPawn::MoveUp_World(float Val)
{
	if (!bWalk)
	{
		Super::MoveUp_World(Val);
	}
}

void AElectroFlyPawn::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (UFloatingPawnMovement* Move = Cast<UFloatingPawnMovement>(GetMovementComponent()))
	{
		const float Height = FMath::Clamp(GetActorLocation().Z / 10000.f, 1.f, 30.f);  // x1 under 100 m, x10 at 1 km
		const float V = bWalk ? (bBoost ? 500.f : 140.f) : Speed * (bBoost ? 5.f : 1.f) * Height;
		Move->MaxSpeed = V;
		Move->Acceleration = V * 4.f;  // up to speed in a quarter second, stops as quickly
		Move->Deceleration = V * 8.f;
	}
	static bool bStartWalk = FParse::Param(FCommandLine::Get(), TEXT("StartWalk"));  // -StartWalk: on foot from the start
	if (bStartWalk && GetWorld()->GetTimeSeconds() > 3.f)
	{
		bStartWalk = false;
		ToggleWalk();
		UE_LOG(LogTemp, Display, TEXT("StartWalk: %s at %s"), bWalk ? TEXT("walking") : TEXT("no ground"), *GetActorLocation().ToString());
	}
	float Z;
	if (bWalk && Ground(GetActorLocation(), Z))  // the eyes 1.65 m over the ground, following steps and slopes
	{
		FVector L = GetActorLocation();
		L.Z = FMath::FInterpTo(L.Z, Z + 165.f, DeltaSeconds, 12.f);
		SetActorLocation(L);
	}
}

AElectroGameMode::AElectroGameMode()
{
	DefaultPawnClass = AElectroFlyPawn::StaticClass();
	HUDClass = AElectroHUD::StaticClass();
}
