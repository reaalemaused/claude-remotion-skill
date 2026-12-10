#include "MotoCrashMonitorComponent.h"
#include "Components/PrimitiveComponent.h"
#include "GameFramework/Actor.h"

UMotoCrashMonitorComponent::UMotoCrashMonitorComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.bStartWithTickEnabled = true;
	// Read the bike AFTER the physics step of this frame.
	PrimaryComponentTick.TickGroup = TG_PostPhysics;
}

void UMotoCrashMonitorComponent::BeginPlay()
{
	Super::BeginPlay();

	UPrimitiveComponent* Root = GetOwner() ? Cast<UPrimitiveComponent>(GetOwner()->GetRootComponent()) : nullptr;
	Body = Root;
	if (Root)
	{
		// "Simulation Generates Hit Events" is required for OnComponentHit on a simulated body.
		Root->SetNotifyRigidBodyCollision(true);
		Root->OnComponentHit.AddUniqueDynamic(this, &UMotoCrashMonitorComponent::HandleBodyHit);
	}
	else
	{
		UE_LOG(LogMotoKit, Warning, TEXT("MotoCrashMonitor on %s: root component is not a primitive; impact detection disabled (tilt detection still works)."), *GetNameSafe(GetOwner()));
	}
}

void UMotoCrashMonitorComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (UPrimitiveComponent* Root = Body.Get())
	{
		Root->OnComponentHit.RemoveDynamic(this, &UMotoCrashMonitorComponent::HandleBodyHit);
	}
	Super::EndPlay(EndPlayReason);
}

void UMotoCrashMonitorComponent::SetArmed(bool bInArmed, AActor* InRider)
{
	bArmed = bInArmed;
	ArmedTime = 0.f;
	RollTimer = 0.f;
	if (InRider)
	{
		Rider = InRider;
	}
}

void UMotoCrashMonitorComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	const AActor* Owner = GetOwner();
	if (!Owner)
	{
		return;
	}
	const float Dt = FMath::Max(DeltaTime, 1.e-4f);

	PrevVelocity = bHasPrevVelocity ? Velocity : Owner->GetVelocity();
	Velocity = Owner->GetVelocity();
	bHasPrevVelocity = true;
	Speed = Velocity.Size();

	const FTransform& Xf = Owner->GetActorTransform();
	const FVector Up = Xf.GetUnitAxis(EAxis::Z);
	RightAxis = Xf.GetUnitAxis(EAxis::Y);

	TiltDeg = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(Up.Z, -1.f, 1.f)));
	// Right axis rising above the horizon = the bike is rolling onto its LEFT side.
	SignedRollDeg = FMath::RadiansToDegrees(FMath::Atan2(RightAxis.Z, FVector2D(RightAxis.X, RightAxis.Y).Size()));

	const float RawUpAccel = FVector::DotProduct((Velocity - PrevVelocity) / Dt, Up);
	SmoothedUpAccel += (RawUpAccel - SmoothedUpAccel) * (1.f - FMath::Exp(-20.f * Dt));

	if (!bArmed)
	{
		return;
	}
	ArmedTime += Dt;
	if (ArmedTime < ArmDelaySeconds)
	{
		return;
	}

	if (TiltDeg > CrashRollDeg)
	{
		if (RollTimer <= 0.f)
		{
			// Speed at the moment the bike went past the limit, before the slide scrubs it off.
			SpeedAtRollStart = PrevVelocity.Size();
			VelocityAtRollStart = PrevVelocity;
		}
		RollTimer += Dt;
		if (RollTimer >= RollHoldSeconds)
		{
			Fire(SpeedAtRollStart, VelocityAtRollStart, SignedRollDeg >= 0.f);
		}
	}
	else
	{
		RollTimer = 0.f;
	}
}

void UMotoCrashMonitorComponent::HandleBodyHit(UPrimitiveComponent* HitComponent, AActor* OtherActor, UPrimitiveComponent* OtherComp, FVector NormalImpulse, const FHitResult& Hit)
{
	if (!bArmed || ArmedTime < ArmDelaySeconds)
	{
		return;
	}
	if (OtherActor && OtherActor == Rider.Get())
	{
		return;
	}
	const FVector Normal = Hit.ImpactNormal;
	if (Normal.Z > ObstacleNormalMaxZ)
	{
		return; // ground, kerb tops, ramps
	}
	// PrevVelocity = velocity before this physics step resolved the contact.
	const float ApproachCms = -FVector::DotProduct(PrevVelocity, Normal);
	if (ApproachCms * MotoUnits::CmPerSecToMph < ImpactApproachMph)
	{
		return;
	}
	// Fall side: the way the bike is already leaning, else away from the side that was struck.
	const bool bLeft = FMath::Abs(SignedRollDeg) > 5.f ? (SignedRollDeg > 0.f) : (FVector::DotProduct(Normal, RightAxis) < 0.f);
	Fire(PrevVelocity.Size(), PrevVelocity, bLeft);
}

void UMotoCrashMonitorComponent::ForceCrash(float SpeedMph, bool bFellToLeft)
{
	const AActor* Owner = GetOwner();
	const FVector Dir = Owner ? Owner->GetActorForwardVector() : FVector::ForwardVector;
	const float SpeedCms = SpeedMph * MotoUnits::MphToCmPerSec;
	bArmed = true;
	Fire(SpeedCms, Dir * SpeedCms, bFellToLeft);
}

void UMotoCrashMonitorComponent::Fire(float SpeedCms, const FVector& BikeVelocity, bool bFellToLeft)
{
	if (!bArmed)
	{
		return;
	}
	bArmed = false;
	RollTimer = 0.f;

	const float Mph = SpeedCms * MotoUnits::CmPerSecToMph;
	const EMotoCrashType Type = Mph < LowSpeedThresholdMph ? EMotoCrashType::LowSpeedTip : EMotoCrashType::HighSpeedCrash;
	UE_LOG(LogMotoKit, Log, TEXT("Moto crash: %s at %.1f mph, fell to the %s"),
		Type == EMotoCrashType::LowSpeedTip ? TEXT("LowSpeedTip") : TEXT("HighSpeedCrash"), Mph, bFellToLeft ? TEXT("left") : TEXT("right"));
	OnCrash.Broadcast(Type, Mph, BikeVelocity, bFellToLeft);
}
