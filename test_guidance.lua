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
    begin(a)
    return a
end
tick(2)
local rear=unit(2,-100000,0)
local flank=unit(2,-100000,3000)
local friendly=unit(1,-100000,1500)
local neutral=unit(0,-100000,1000)
local far=unit(2,-100000,6000)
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
assert(p.w_CurrentTargettingAngle==46.5 and one.ConeAngle==46.5,"angles do not compound")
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
tick(7)
assert(rocket.life==18 and one.life==55 and ai.life==nil)
assert(rocket.ProjectileMovement.Velocity.Y>0)
assert(bomb.BlastRadius==160 and bomb.w_BaseDamage==160 and bomb.yaw>0)
assert(rocket.g_BaseDamage==150 and rocket.yaw==bomb.yaw)
assert(rack.GuidanceFactor==1.35 and rack.yaw>rocket.yaw)
one.dead=true
flank.ParentActor.g_Health=0
tick(14)
assert(math.abs(two.yaw)>179,"reacquisition")
reset()
units={unit(2,4000001,0)}
local outside=fire("MISSILE_MICRO_PLAYER_C",p)
tick(14)
assert(not outside.yaw,"40 km search bound")
print("PASS: launch, steering, rear targets, dispersion, hit filtering, guidance tiers, range and map reset")
