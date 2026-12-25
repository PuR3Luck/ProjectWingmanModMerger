-- Run with Lua 5.4 in the source directory, outside the game.
local ctx=setmetatable({}, {__index=_G})
function ctx.type(v)
    if type(v)=="table" and v.mock then return "userdata" end
    return type(v)
end
local begin,update,reset
function ctx.RegisterBeginPlayPostHook(f) begin=f end
function ctx.RegisterLoadMapPreHook(f) reset=f end
function ctx.LoopInGameThreadWithDelay(ms,f) assert(ms==25) update=f end
local serial=0
local function actor(name,x,y)
    serial=serial+1
    local a={mock=true,id=serial,name=name,pos={X=x or 0,Y=y or 0,Z=0},g_Health=100}
    function a:IsValid() return not self.dead end
    function a:GetAddress() return self.id end
    function a:GetClass() return self end
    function a:GetFName() return self end
    function a:ToString() return self.name end
    function a:K2_GetActorLocation() return self.pos end
    function a:GetVelocity() return {X=0,Y=0,Z=0} end
    function a:GetActorForwardVector()
        local yaw=math.rad(self.yaw or 0)
        return {X=math.cos(yaw),Y=math.sin(yaw),Z=0}
    end
    function a:K2_SetActorRotation(r) self.yaw=r.Yaw end
    function a:GetOwner() return self.owner end
    function a:GetLifeSpan() return self.life or 10 end
    function a:SetLifeSpan(n) self.life=n end
    function a:GetAttachParentActor() return nil end
    function a:ApplyHit(d,u) assert(u) self.g_Health=self.g_Health-d end
    function a:get() return self end
    return a
end
local time=0
local p,pc=actor("FlyingPawn_C"),actor("Controller")
function pc:K2_GetPawn() return p end
function p:IsPlayerControlled() return true end
function p:GetGameTimeSinceCreation() return time end
p.LockonCooldown,p.t_TargettingSystemCooldown=0.5,0.35
p.g_Team,p.t_PlayerGameUnitRef,p.w_CurrentTargettingAngle=1,actor("GameUnit_C"),30
for i=1,4 do p["WeaponArray"..i]={ForEach=function() end} end
local units={}
local function unit(team,x,y)
    local u=actor("GameUnit_C")
    u.g_Targettable,u.g_Team,u.ParentActor=true,team,actor("GroundUnit_Base_C",x,y)
    units[#units+1]=u
    return u
end
function ctx.FindFirstOf() return pc end
function ctx.FindAllOf() return units end
function ctx.print(s) assert(not s:find("bypassed") and not s:find("lua:"),s) end
assert(loadfile("guidance.lua","t",ctx))()
local function tick(n)
    for _=1,n do time=time+0.025 update() end
end
local function fire(name,owner)
    local a=actor(name)
    a.Instigator,a.s_launched,a.g_BaseDamage=owner,true,100
    a.p_CurrentForwardSpeed,a.GuidanceFactor,a.ConeAngle=100000,1,30
    a.MissileDetonationRadius,a.MissileLifetime=1000,10
    begin(a)
    return a
end
-- UE4SS exposes a lock list as TArray userdata. Treating it as an actor
-- previously raised "TArray index out of range" and dropped that shot.
local function locks(items)
    local list={mock=true}
    function list:ForEach(fn)
        for i,obj in ipairs(items) do
            fn(i,{get=function() return obj end})
        end
    end
    return setmetatable(list,{__index=function() error("TArray index out of range") end})
end
tick(2)
local wing=unit(1,30000,0)
local left=unit(2,50000,-30000)
local right=unit(2,50000,30000)
p.t_CurrentLockedTarget=locks({})
local delayed=fire("QAAM_C",p)
tick(2)
p.t_CurrentTarget=right
p.t_CurrentLockedTarget=locks({wing,left,right})
tick(7)
assert(delayed.yaw and delayed.yaw>0,"empty lock list retries and prefers selected hostile")
delayed.m_Target=left
tick(10)
assert(delayed.yaw<0,"late projectile target takes priority over initial lock list")
local explicit=fire("QAAM_C",p)
explicit.m_Target=left
tick(6)
assert(explicit.yaw<0,"projectile target overrides HUD selection")
p.t_CurrentLockedTarget=left
local single=fire("QAAM_C",p)
tick(6)
assert(single.yaw<0,"single target remains supported")
p.t_CurrentTarget,p.t_CurrentLockedTarget=nil,nil
p.w_CurrentTargettingAngle=30
units={}
reset()
print("PASS: missing, empty, multiple and single lock targets")
tick(2)
p.LockonCooldown,p.t_TargettingSystemCooldown=0.475,0.325
local rear=unit(2,-100000,0)
local flank=unit(2,-100000,3000)
local friendly=unit(1,-100000,1500)
local neutral=unit(0,-100000,1000)
local far=unit(2,-100000,4000)
local shield=unit(2,-100000,250)
shield.Immunity=true
local one,two=fire("MISSILE_MICRO_C",p),fire("MISSILE_MICRO_PLAYER_C",p)
local ai=fire("MISSILE_MICRO_C",actor("Other"))
local rack=fire("QAAM_C",p)
rack.s_launched=false
tick(45)
assert(one.g_BaseDamage==200 and math.abs(one.yaw)>179,"rear hemisphere")
assert(two.yaw>175 and two.yaw<179,"salvo distribution")
assert(ai.g_BaseDamage==100 and not ai.yaw,"AI isolation")
assert(rack.GuidanceFactor==1,"attached")
assert(p.w_CurrentTargettingAngle==58.5 and one.ConeAngle==58.5,"angles do not compound")
one.pos.X=-101950
tick(1)
local hp=flank.ParentActor.g_Health
assert(hp<100 and hp>0 and far.ParentActor.g_Health==100,"swept fuse and falloff")
tick(2)
assert(hp==flank.ParentActor.g_Health and rear.ParentActor.g_Health==100,"one burst, native primary")
for _,u in ipairs({friendly,neutral,shield}) do assert(u.ParentActor.g_Health==100) end
p.t_CurrentTarget=flank
rack.s_launched,rack.m_Target=true,flank
local bomb=fire("UGBL_C",p)
bomb.BlastRadius,bomb.w_BaseDamage,bomb.IsReleased=100,100,true
local rocket=fire("SUB_URS_C",p)
rocket.ProjectileMovement=actor("ProjectileMovementComponent")
rocket.ProjectileMovement.Velocity={X=10000,Y=0,Z=0}
rocket.ProjectileMovement.HomingAccelerationMagnitude=1000
tick(7)
assert(rocket.life==36 and one.life==60 and bomb.life==45 and ai.life==nil)
assert(p.LockonCooldown==0.08 and p.t_TargettingSystemCooldown==0.08)
assert(one.MissileLifetime==60 and ai.MissileLifetime==10 and rack.life==60)
assert(rocket.ProjectileMovement.Velocity.Y>0)
local v=rocket.ProjectileMovement.Velocity
assert(rocket.ProjectileMovement.HomingAccelerationMagnitude==1250)
assert(math.abs(math.sqrt(v.X*v.X+v.Y*v.Y+v.Z*v.Z)-11000)<0.1)
assert(math.abs(rocket.p_CurrentForwardSpeed-110000)<0.01 and math.abs(rack.p_CurrentForwardSpeed-108000)<0.01)
assert(math.abs(one.p_CurrentForwardSpeed-115000)<0.01 and math.abs(bomb.p_CurrentForwardSpeed-108000)<0.01)
assert(ai.p_CurrentForwardSpeed==100000 and ai.MissileDetonationRadius==1000)
assert(one.MissileDetonationRadius==1300 and rack.MissileDetonationRadius==1150)
assert(rocket.MissileDetonationRadius==1250 and bomb.MissileDetonationRadius==1250)
assert(bomb.BlastRadius==140 and bomb.w_BaseDamage==160 and bomb.yaw>0)
assert(rocket.g_BaseDamage==150 and rocket.yaw>bomb.yaw)
assert(rack.GuidanceFactor==1.15 and rack.yaw>rocket.yaw)
one.dead=true
flank.ParentActor.g_Health=0
tick(14)
assert(math.abs(two.yaw)>179,"reacquisition")
reset()
units={unit(2,5000001,0)}
local outside=fire("MISSILE_MICRO_PLAYER_C",p)
tick(14)
assert(not outside.yaw,"50 km search bound")
unit(2,0,5000000)
tick(24)
assert(outside.yaw and outside.yaw>0,"50 km inclusive")
reset()
units={}
p.LockonCooldown,p.t_TargettingSystemCooldown=true,0.2
tick(3)
p.t_TargettingSystemCooldown=0.225
tick(1)
assert(p.LockonCooldown==true and p.t_TargettingSystemCooldown==0.225,"ignore booleans and increasing timers")
local moving=unit(2,300000,0)
function moving.ParentActor:GetVelocity() return {X=0,Y=35000,Z=0} end
local crossing=fire("MSSL_C",p)
crossing.m_Target=moving
tick(1)
for i=1,10 do
    crossing.pos.X=i*2700
    tick(1)
end
assert(crossing.yaw==0,"steady bearing ignores misleading reported velocity")
for i=1,10 do
    crossing.pos.X=crossing.pos.X+2700
    moving.ParentActor.pos.Y=i*875
    tick(1)
end
assert(crossing.yaw>1 and crossing.yaw<10,"respond to observed drift without projecting two seconds")
moving.ParentActor.pos.Y=300000
tick(1)
local before=crossing.yaw
moving.g_Targettable=false
tick(3)
assert(crossing.yaw>before,"short dropout retains course correction")
tick(55)
crossing.yaw=0
tick(4)
assert(crossing.yaw==0,"stop after retention window")
moving.g_Targettable=true
tick(5)
assert(crossing.yaw>0,"reacquire after dropout")
moving.Immunity=true
crossing.yaw=0
tick(1)
assert(crossing.yaw==0,"never coast onto immune units")
local late=fire("XMA_C",p)
late.p_CurrentForwardSpeed=0
late.life=90
late.MissileLifetime=120
late.MissileDetonationRadius=nil
tick(6)
late.p_CurrentForwardSpeed=50000
tick(20)
assert(math.abs(late.p_CurrentForwardSpeed-54000)<0.01 and late.life==60 and late.MissileLifetime==60)
local inert=fire("CANNON_AI_C",p)
tick(10)
assert(inert.p_CurrentForwardSpeed==100000 and not inert.life)
reset()
units={}
p.t_CurrentTarget,p.t_CurrentLockedTarget=nil,nil
local launcher=actor("WeaponBase_BMLAA_C")
local pod=actor("BMLAA_C")
launcher.SalvoRef=pod
pod.w_Firing,pod.w_SalvoProjectileCount,pod.w_FireDelay=true,44,0.07
function p.WeaponArray4:ForEach(callback) callback(1,launcher) end
tick(6)
assert(pod.w_SalvoProjectileCount==44,"do not alter a firing pod")
pod.w_Firing=false
tick(6)
assert(pod.w_SalvoProjectileCount==48 and pod.w_FireDelay==0.025)
local swarm={}
for i=1,pod.w_SalvoProjectileCount do
    local shot=fire("MISSILE_MICRO_C",nil)
    shot.owner=pod
    swarm[i]=shot
end
tick(8)
for _,shot in ipairs(swarm) do assert(not shot.yaw,"empty sky") end
local air=unit(2,-50000,0)
air.ParentActor.name="AirUnit_C"
local ship=unit(2,0,60000)
ship.ParentActor.name="ShipUnit_C"
unit(2,0,-70000)
unit(1,1000,0)
unit(0,500,0)
tick(55)
local counts={0,0,0}
for _,shot in ipairs(swarm) do
    assert(shot.yaw and shot.g_BaseDamage==200)
    local group=math.abs(shot.yaw)>179 and 1 or (shot.yaw>0 and 2 or 3)
    counts[group]=counts[group]+1
end
assert(counts[1]==16 and counts[2]==16 and counts[3]==16,"48 missiles shared among air, ship and ground without HUD targets")
reset()
units={}
tick(2)
local lookups=0
for i=1,120 do
    local u=unit(2,500000+i*1000,i*4000)
    function u.ParentActor:K2_GetActorLocation() lookups=lookups+1 return self.pos end
end
-- Stress test two overlapping 48-shot salvos.
for i=1,96 do fire("MISSILE_MICRO_PLAYER_C",p) end
tick(1)
assert(lookups<=120+96 and lookups>=120,"share candidate positions within each tick")
local startingReads=lookups
tick(4)
assert(lookups-startingReads==2*96,"throttle distant swarm updates")
print("PASS: shared target samples and distant swarm timing")
print("PASS: 48-shot pod, empty HUD, delayed targets, all directions and hostile-only distribution")
print("PASS: ownership, launch, lock time and angle, turn ramp, response, lead, retention, speed, life, radii and salvo targeting")
-- Run the same game hooks with independent class overrides and the legacy mode.
local file=assert(io.open("guidance.lua","r"))
local source=file:read("a")
file:close()
local edited=source:gsub("MSSL=60","MSSL=47"):gsub("MISSILE_MICRO=60","MISSILE_MICRO=75")
edited=edited:gsub('missileMode = "bearing"','missileMode = "prediction"')
assert(load(edited,"custom timers","t",ctx))()
units={}
local testTarget=unit(2,300000,0)
function testTarget.ParentActor:GetVelocity() return {X=0,Y=35000,Z=0} end
local standard=fire("MSSL_C",p)
standard.m_Target=testTarget
local special=fire("QAAM_C",p)
local micro=fire("MISSILE_MICRO_C",p)
local other=fire("MISSILE_MICRO_PLAYER_C",p)
tick(14)
assert(standard.life==47 and standard.MissileLifetime==47 and special.life==60)
assert(micro.life==75 and micro.MissileLifetime==75 and other.life==60)
assert(standard.yaw>12 and standard.yaw<14,"prediction mode remains selectable")
print("PASS: separate class timers and prediction fallback")
