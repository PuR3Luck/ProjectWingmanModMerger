-- Wingman Hangar, optional UE4SS 4.0 flight script. Distances in metres.
-- Copy as ue4ss/Mods/WingmanGuidance/Scripts/main.lua. Restart after edits.
local cfg = {
    bmlRange = 40000, groundRange = 10000,
    bmlDamage = 2.0, bmlFuse = 18, bmlSplash = 55, splashFraction = 0.55,
    bombDamage = 1.6, rocketDamage = 1.5, blastScale = 1.6,
    -- Maximum additional steering rates in degrees per second.
    bmlTurn = 210, missileTurn = 110, groundTurn = 55,
    angleScale = 1.55, guidanceScale = 1.35, leadSeconds = 2.5,
    tickMs = 25, scanSeconds = 0.55, guidedGround = true,
    missileLife = 55, rocketLife = 18
}
local kinds = {}
for _, name in ipairs({"MSSL","QAAM","XMA","HISM","HVSM","AGM","SAAM","ASM","AAD","RDBM","EUBM"}) do
    kinds[name.."_C"] = "missile"
end
kinds.MISSILE_MICRO_C, kinds.MISSILE_MICRO_PLAYER_C = "bml", "bml"
if cfg.guidedGround then
    for _, name in ipairs({"URKTS","URM","URMB","SUB_URM","SUB_URS"}) do kinds[name.."_C"] = "rocket" end
    for _, name in ipairs({"BOMB_BASE","CBU16","UGBL","UGBS","GBS","BDU16"}) do kinds[name.."_C"] = "bomb" end
end
local pendingKill = EInternalObjectFlags and EInternalObjectFlags.PendingKill
local function valid(o)
    return type(o)=="userdata" and o:IsValid() and not (pendingKill and o:HasAnyInternalFlags(pendingKill))
end
local function nameOf(o) return o:GetClass():GetFName():ToString() end
local function same(a,b) return valid(a) and valid(b) and a:GetAddress()==b:GetAddress() end
local function read(o,k) return o[k] end
local function field(o,k)
    local ok,v = pcall(read,o,k)
    if ok then return v end
end
local function write(o,k,v) o[k]=v end
local function scaled(o,k,factor)
    local n=field(o,k)
    if type(n)=="number" and n>0 then pcall(write,o,k,n*factor) end
end
local function wider(n)
    if type(n)~="number" or n<=0 then return n end
    if n<1 then return math.cos(math.min(math.pi/2, math.acos(n)*cfg.angleScale)) end
    if n>=2 and n<90 then return math.min(90,n*cfg.angleScale) end
    return n
end
local function delta(a,b)
    return {x=a.X-b.X,y=a.Y-b.Y,z=a.Z-b.Z}
end
local function dot(a,b) return a.x*b.x+a.y*b.y+a.z*b.z end
local function length(a) return math.sqrt(dot(a,a)) end
local function closest(a,b)
    if not a then return length(b) end
    local d={x=b.x-a.x,y=b.y-a.y,z=b.z-a.z}
    local t=math.max(0,math.min(1,-dot(a,d)/math.max(1,dot(d,d))))
    return length({x=a.x+d.x*t,y=a.y+d.y*t,z=a.z+d.z*t})
end
local function step(angle,goal,limit)
    local diff=(goal-angle+180)%360-180
    return angle+math.max(-limit,math.min(limit,diff))
end
local function steer(m,r,dt)
    local a=m.actor
    local rate=cfg.groundTurn
    if m.kind=="bml" then rate=cfg.bmlTurn elseif m.kind=="missile" then rate=cfg.missileTurn end
    local speed=field(a,"p_CurrentForwardSpeed")
    local x,y,z=r.x,r.y,r.z
    if type(speed)=="number" and speed>1000 then
        local v=m.unit.ParentActor:GetVelocity()
        local lead=math.min(cfg.leadSeconds,length(r)/speed)
        x,y,z=x+v.X*lead,y+v.Y*lead,z+v.Z*lead
    end
    local f=a:GetActorForwardVector()
    local function pitch(dx,dy,dz) return math.deg(math.atan(dz,math.sqrt(dx*dx+dy*dy))) end
    local yaw=step(math.deg(math.atan(f.Y,f.X)),math.deg(math.atan(y,x)),rate*dt)
    local tilt=step(pitch(f.X,f.Y,f.Z),pitch(x,y,z),rate*dt)
    a:K2_SetActorRotation({Pitch=tilt,Yaw=yaw,Roll=0},true)
    -- Some bomb/rocket actors integrate velocity independently of their heading.
    if valid(m.movement) then
        local v=m.movement.Velocity
        local speedNow=math.sqrt(v.X*v.X+v.Y*v.Y+v.Z*v.Z)
        local dir=a:GetActorForwardVector()
        if speedNow>100 then
            pcall(write,m.movement,"Velocity",{X=dir.X*speedNow,Y=dir.Y*speedNow,Z=dir.Z*speedNow})
        end
    end
end

local shots,pool,assigned,reported={},{},{},{}
local pc,pawn,clock,nextScan,oldAngle,newAngle
local function once(k,msg)
    if not reported[k] then reported[k]=true print("[WingmanGuidance] "..msg.."\n") end
end
local function reset()
    shots,pool,assigned,reported={},{},{},{}
    pc,pawn,clock,nextScan,oldAngle,newAngle=nil,nil,nil,nil,nil,nil
end
local function hostile(u)
    if not valid(u) or u.g_Targettable~=true or u.Immunity or u.PermaDisable then return false end
    local team=u.g_Team
    if not team or team==0 or team==pawn.g_Team then return false end
    local target=u.ParentActor
    return valid(target) and type(target.g_Health)=="number" and target.g_Health>0
end
local function scan(t)
    if nextScan and t<nextScan then return end
    pool={}
    for _,u in ipairs(FindAllOf("GameUnit_C") or {}) do
        if hostile(u) then pool[#pool+1]=u end
    end
    nextScan=t+cfg.scanSeconds
end
local function release(m)
    if m.key then assigned[m.key]=math.max(0,(assigned[m.key] or 1)-1) end
    m.key,m.unit,m.previous=nil,nil,nil
end
local function pick(m,pos,t)
    release(m)
    local a=m.actor
    if m.kind=="bml" then
        scan(t)
        local best
        for _,u in ipairs(pool) do
            if hostile(u) then
                local dist=length(delta(u.ParentActor:K2_GetActorLocation(),pos))
                local id=u:GetAddress()
                local score=dist+100*cfg.bmlRange*(assigned[id] or 0)
                if dist<=100*cfg.bmlRange and (not best or score<best) then
                    m.unit,m.key,best=u,id,score
                end
            end
        end
        if m.key then assigned[m.key]=(assigned[m.key] or 0)+1 end
    else
        for _,k in ipairs({"m_Target","t_Target"}) do
            local u=field(a,k)
            if valid(u) and nameOf(u)=="GameUnit_C" and hostile(u) then m.unit=u break end
        end
        if not m.unit and m.kind~="missile" then
            local u=pawn.t_CurrentTarget
            if hostile(u) then
                local n=nameOf(u.ParentActor)
                if (n:find("^GroundUnit") or n:find("^ShipUnit") or n:find("^LandShip"))
                    and length(delta(u.ParentActor:K2_GetActorLocation(),pos))<=cfg.groundRange*100 then m.unit=u end
            end
        end
    end
    m.retry=t+0.25
end
local function burst(m,t)
    -- Keep the primary native impact. Only secondary targets receive scripted splash.
    local a=m.actor
    local damage=field(a,"g_BaseDamage")
    if type(damage)~="number" or damage<=0 then return end
    scan(t)
    local center=m.unit.ParentActor:K2_GetActorLocation()
    local hit={[m.unit.ParentActor:GetAddress()]=true}
    for _,u in ipairs(pool) do
        if hostile(u) and not hit[u.ParentActor:GetAddress()] then
            local d=length(delta(u.ParentActor:K2_GetActorLocation(),center))/100
            if d<cfg.bmlSplash then
                hit[u.ParentActor:GetAddress()]=true
                u.ParentActor:ApplyHit(damage*cfg.splashFraction*(1-d/cfg.bmlSplash),pawn.t_PlayerGameUnitRef)
            end
        end
    end
end
local function tune(m,t)
    local a=m.actor
    m.started=t
    if m.kind=="bomb" or m.kind=="rocket" then
        m.movement=field(a,"ProjectileMovement")
    end
    if m.kind~="bomb" then
        local minimum=m.kind=="rocket" and cfg.rocketLife or cfg.missileLife
        local ok,life=pcall(function() return a:GetLifeSpan() end)
        if ok and type(life)=="number" and life>0 and life<minimum then a:SetLifeSpan(minimum) end
    end
    if m.kind=="bomb" then
        scaled(a,"BombInterpSpeed",cfg.guidanceScale)
        scaled(a,"BlastRadius",cfg.blastScale)
        scaled(a,"w_BaseDamage",cfg.bombDamage)
    else
        if m.kind=="bml" then scaled(a,"g_BaseDamage",cfg.bmlDamage) end
        if m.kind=="rocket" then
            scaled(a,"g_BaseDamage",cfg.rocketDamage)
            scaled(a,"BlastRadius",cfg.blastScale)
        end
        for _,k in ipairs({"GuidanceFactor","MissileInputMultiplier","l_Turn speed","l_YawSpeed"}) do
            scaled(a,k,cfg.guidanceScale)
        end
        for _,k in ipairs({"ConeAngle","LockOnAngle"}) do
            local n=field(a,k)
            if n~=wider(n) then pcall(write,a,k,wider(n)) end
        end
    end
    once(m.kind,"Player projectile detected: "..nameOf(a))
end
local function flight(m,t,dt)
    local a=m.actor
    if not valid(a) then return true end
    if not m.started then
        local inst=a.Instigator
        if not same(inst,pawn) and not same(field(a,"g_Owner"),pawn.t_PlayerGameUnitRef)
            and not same(a:GetOwner(),pawn) and not m.rack then
            m.wait=m.wait+dt
            return m.wait>1
        end
        local launched=field(a,"s_launched")
        if launched==false or (m.kind=="bomb" and field(a,"IsReleased")==false) then return end
        if launched==nil and valid(a:GetAttachParentActor()) then return end
        tune(m,t)
    end
    if t-m.started>100 then return true end
    local pos=a:K2_GetActorLocation()
    if not hostile(m.unit) and (not m.retry or t>=m.retry) then pick(m,pos,t) end
    if not hostile(m.unit) then return end
    local r=delta(m.unit.ParentActor:K2_GetActorLocation(),pos)
    if m.kind=="bml" and not m.burst and closest(m.previous,r)<=cfg.bmlFuse*100 then
        m.burst=true
        burst(m,t)
    end
    m.previous=r
    if t-m.started>=0.075 then steer(m,r,dt) end
end
local function track(a,rack)
    if not valid(a) then return end
    local kind=kinds[nameOf(a)]
    if not kind then return end
    local key=a:GetAddress()
    if not shots[key] or not valid(shots[key].actor) then
        shots[key]={actor=a,kind=kind,wait=0}
    end
    if rack then shots[key].rack=true end
end
local function racks()
    for i=1,4 do
        pawn["WeaponArray"..i]:ForEach(function(_,ref)
            local w=ref:get()
            if valid(w) then track(field(w,"MissileRef"),true) end
        end)
    end
end
local nextRack=0
local function update()
    if not valid(pc) then pc=FindFirstOf("WingmanPlayerController_C") end
    if not valid(pc) then return end
    local p=pc:K2_GetPawn()
    if not valid(p) or nameOf(p)~="FlyingPawn_C" or not p:IsPlayerControlled()
        or not valid(p.t_PlayerGameUnitRef) or p.g_IsDestroyed then return end
    local t=p:GetGameTimeSinceCreation()
    if not same(p,pawn) then
        if pawn then reset() end
        pawn,clock,nextRack=p,t,0
        once("flight","Pilot ready")
    end
    local dt=math.min(0.10,t-clock)
    clock=t
    if dt<=0 then return end
    local n=field(p,"w_CurrentTargettingAngle")
    if type(n)=="number" and (not newAngle or math.abs(n-newAngle)>0.00001) then
        oldAngle,newAngle=n,wider(n)
        if oldAngle~=newAngle then pcall(write,p,"w_CurrentTargettingAngle",newAngle) end
    end
    if t>=nextRack then nextRack=t+0.20 pcall(racks) end
    for id,m in pairs(shots) do
        local ok,done=pcall(flight,m,t,dt)
        if not ok then once("error"..m.kind,m.kind.." bypassed: "..tostring(done)) end
        if not ok or done then release(m) shots[id]=nil end
    end
end
RegisterLoadMapPreHook(reset)
RegisterBeginPlayPostHook(function(ctx) pcall(track,ctx:get(),false) end)
LoopInGameThreadWithDelay(cfg.tickMs,function()
    local ok,err=pcall(update)
    if not ok then once("error",tostring(err)) end
end)
once("init","Loaded experimental guidance")
