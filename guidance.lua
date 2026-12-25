-- Wingman Hangar, optional UE4SS 4.0 flight script. Distances in metres.
-- Copy as ue4ss/Mods/WingmanGuidance/Scripts/main.lua. Restart after edits.
local cfg = {
    bmlRange = 50000, groundRange = 10000,
    bmlCount = 96, bmlInterval = 0.025,
    bmlDamage = 2.0, bmlFuse = 18, bmlSplash = 35, splashFraction = 0.55,
    bombDamage = 1.6, rocketDamage = 1.5, blastScale = 1.4,
    -- Flight assists for the player's guided weapons. Rates are per axis.
    lockCooldown = 0.08, angleScale = 1.95, guidanceScale = 1.35, accelScale = 1.25,
    missileMode = "bearing", -- "prediction" restores the old flight assist
    missileLife = {
        MSSL=60, QAAM=60, XMA=60, HISM=60, HVSM=60, AGM=60,
        SAAM=60, ASM=60, AAD=60, RDBM=60, EUBM=60,
        MISSILE_MICRO=60, MISSILE_MICRO_PLAYER=60,
    },
    leadSeconds = 4.0, retention = 1.25, retrySeconds = 0.075,
    tickMs = 25, scanSeconds = 0.4, guidedGround = true,
    distantBml = 1500, distantInterval = 0.05,
    -- Additional deg/s, deg/s^2, speed factor, flight life (s), fuse factor.
    profiles = {
        bml     = {turn=285, accel=2200, speed=1.15, life=60, fuse=1.30},
        missile = {turn=105, accel=780, speed=1.08, life=60, fuse=1.15,
                   guidance=1.15, input=1.10, lead=2.0},
        rocket  = {turn=95,  accel=760,  speed=1.10, life=36, fuse=1.25},
        bomb    = {turn=85,  accel=670,  speed=1.08, life=45, fuse=1.25},
    }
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
-- Ramp up on a course change and brake at the desired heading.
local function step(angle,goal,rate,profile,dt)
    local diff=(goal-angle+180)%360-180
    if math.abs(diff)<0.001 then return goal,0 end
    local limit=math.min(profile.turn,math.sqrt(2*profile.accel*math.abs(diff)))
    local desired=diff<0 and -limit or limit
    local change=dt*profile.accel
    rate=rate+math.max(-change,math.min(change,desired-rate))
    if rate*diff>0 and math.abs(rate*dt)>=math.abs(diff) then return goal,0 end
    return angle+rate*dt,rate
end
local function vec(v) return {x=v.X,y=v.Y,z=v.Z} end
local function advance(r,v,s)
    return {x=r.x+v.x*s,y=r.y+v.y*s,z=r.z+v.z*s}
end
local function motion(m,target,t)
    local pos=vec(target:K2_GetActorLocation())
    local v=vec(target:GetVelocity())
    -- Some scripted aircraft report no velocity. Reject world-origin shifts.
    if length(v)<1 and m.lastPos and t>m.lastSeen then
        local approx=advance(pos,m.lastPos,-1)
        approx=advance({x=0,y=0,z=0},approx,1/(t-m.lastSeen))
        if length(approx)<200000 then v=approx end
    end
    m.lastPos,m.lastSeen,m.velocity=pos,t,v
end
-- Game-only bearing assist. Read the change in target direction from two
-- world-space samples, independent of the rotation applied by the game.
local function bearing(m,r,f)
    local prev=m.previous
    if not prev or m.coasting then return r.x,r.y,r.z end
    local d2=dot(r,r)
    local old2=dot(prev,prev)
    if d2<1 or d2>=old2 then return r.x,r.y,r.z end
    local d=math.sqrt(d2)
    local facing=(r.x*f.X+r.y*f.Y+r.z*f.Z)/d
    -- Turn a rear-facing BML-U toward its target before following drift.
    if facing<0.8 then return r.x,r.y,r.z end
    local scale=d/math.sqrt(old2)
    local dx,dy,dz=r.x-prev.x*scale,r.y-prev.y*scale,r.z-prev.z*scale
    if dx*dx+dy*dy+dz*dz>0.04*d2 then return r.x,r.y,r.z end
    local gain=math.min(3,0.8*scale/(1-scale))
    return f.X*d+gain*dx,f.Y*d+gain*dy,f.Z*d+gain*dz
end
local function steer(m,r,dt)
    local a,profile=m.actor,cfg.profiles[m.kind]
    local f=a:GetActorForwardVector()
    local x,y,z
    if m.life and cfg.missileMode=="bearing" then
        x,y,z=bearing(m,r,f)
    else
        local speed=field(a,"p_CurrentForwardSpeed")
        if type(speed)~="number" or speed<=100 then speed=length(vec(a:GetVelocity())) end
        if speed<=100 and valid(m.movement) then speed=length(vec(m.movement.Velocity)) end
        local aim=r
        if speed>100 and m.velocity then
            -- Refine the game's aim point for crossing or receding targets.
            for _=1,3 do
                aim=advance(r,m.velocity,math.min(profile.lead or cfg.leadSeconds,length(aim)/speed))
            end
        end
        x,y,z=aim.x,aim.y,aim.z
    end
    local function pitch(dx,dy,dz) return math.deg(math.atan(dz,math.sqrt(dx*dx+dy*dy))) end
    local yaw,tilt
    yaw,m.yawRate=step(math.deg(math.atan(f.Y,f.X)),math.deg(math.atan(y,x)),m.yawRate or 0,profile,dt)
    tilt,m.pitchRate=step(pitch(f.X,f.Y,f.Z),pitch(x,y,z),m.pitchRate or 0,profile,dt)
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
local pods={}
local pc,pawn,clock,nextScan,oldAngle,newAngle
local cooldowns={}
local function once(k,msg)
    if not reported[k] then reported[k]=true print("[WingmanGuidance] "..msg.."\n") end
end
local function reset()
    shots,pool,assigned,reported={},{},{},{}
    pods={}
    cooldowns={}
    pc,pawn,clock,nextScan,oldAngle,newAngle=nil,nil,nil,nil,nil,nil
end
local function enemy(u)
    if not valid(u) or u.Immunity or u.PermaDisable then return false end
    local team=u.g_Team
    if not team or team==0 or team==pawn.g_Team then return false end
    local target=u.ParentActor
    return valid(target) and type(target.g_Health)=="number" and target.g_Health>0
end
local function hostile(u) return enemy(u) and u.g_Targettable==true end
local function scan(t)
    if nextScan and t<nextScan then return end
    pool={}
    for _,u in ipairs(FindAllOf("GameUnit_C") or {}) do
        if hostile(u) then pool[#pool+1]={unit=u,id=u:GetAddress()} end
    end
    nextScan=t+cfg.scanSeconds
end
-- Each candidate gets at most one location query per guidance tick.
-- Only cache plain numbers across Lua calls, never temporary FVector wrappers.
local function candidate(entry,t)
    if entry.stamp~=t then
        local u=entry.unit
        entry.stamp,entry.pos=t,nil
        if hostile(u) then
            local pos=u.ParentActor:K2_GetActorLocation()
            entry.pos={X=pos.X,Y=pos.Y,Z=pos.Z}
        end
    end
    return entry.pos
end
local function distance2(a,b)
    local x,y,z=a.X-b.X,a.Y-b.Y,a.Z-b.Z
    return x*x+y*y+z*z
end
local function release(m)
    if m.key then assigned[m.key]=math.max(0,(assigned[m.key] or 1)-1) end
    m.key,m.unit,m.previous,m.fallback=nil,nil,nil,nil
    m.lastSeen,m.lastPos,m.velocity,m.yawRate,m.pitchRate=nil,nil,nil,nil,nil
end
-- Lock fields can contain either an actor or a UE4SS TArray. Both are
-- userdata, but indexing an array with an actor method name can throw.
local function asUnit(o)
    if not valid(o) then return end
    if nameOf(o)~="GameUnit_C" then o=field(o,"g_SelfGameUnitRef") end
    if valid(o) and nameOf(o)=="GameUnit_C" and hostile(o) then return o end
end
local function readLocks(value)
    if type(value)~="userdata" then return end
    if type(field(value,"ForEach"))~="function" then return asUnit(value) end
    local best
    local ok,current=pcall(asUnit,field(pawn,"t_CurrentTarget"))
    if not ok then current=nil end
    value:ForEach(function(_,ref)
        local good,u=pcall(function() return asUnit(ref:get()) end)
        if good and u and (not best or same(u,current)) then best=u end
    end)
    return best
end
local function resolveLock(value)
    local ok,u=pcall(readLocks,value)
    if ok then return u end
    once("lockread","Unreadable lock reference, retrying: "..tostring(u))
    return nil
end
local function projectileTarget(a)
    return resolveLock(field(a,"m_Target")) or resolveLock(field(a,"t_Target"))
end
local function pick(m,pos,t)
    release(m)
    local a=m.actor
    if m.kind=="bml" then
        scan(t)
        local best
        local max2=(100*cfg.bmlRange)^2
        local origin={X=pos.X,Y=pos.Y,Z=pos.Z}
        for _,entry in ipairs(pool) do
            local location=candidate(entry,t)
            if location then
                local dist2=distance2(location,origin)
                local score=dist2+max2*(assigned[entry.id] or 0)
                if dist2<=max2 and (not best or score<best) then
                    m.unit,m.key,best=entry.unit,entry.id,score
                end
            end
        end
        if m.key then assigned[m.key]=(assigned[m.key] or 0)+1 end
    else
        m.unit=projectileTarget(a)
        if not m.unit and m.kind=="missile" and t-m.started<0.25 then
            m.unit=resolveLock(field(pawn,"t_CurrentLockedTarget"))
            m.fallback=m.unit~=nil
            if m.fallback then once("locklist","Using launch lock while waiting for projectile target") end
        end
        if not m.unit and m.kind~="missile" then
            local u=resolveLock(field(pawn,"t_CurrentTarget"))
            if hostile(u) then
                local n=nameOf(u.ParentActor)
                if (n:find("^GroundUnit") or n:find("^ShipUnit") or n:find("^LandShip"))
                    and length(delta(u.ParentActor:K2_GetActorLocation(),pos))<=cfg.groundRange*100 then m.unit=u end
            end
        end
    end
    m.retry=t+cfg.retrySeconds
    if m.kind=="bml" and not m.unit and nextScan then m.retry=nextScan end
end
local function burst(m,t)
    -- Keep the primary native impact. Only secondary targets receive scripted splash.
    local a=m.actor
    local damage=field(a,"g_BaseDamage")
    if type(damage)~="number" or damage<=0 then return end
    scan(t)
    local center=m.unit.ParentActor:K2_GetActorLocation()
    local hit={[m.unit.ParentActor:GetAddress()]=true}
    for _,entry in ipairs(pool) do
        local pos=candidate(entry,t)
        local u=entry.unit
        local d2=pos and distance2(pos,center)
        if d2 and d2<(cfg.bmlSplash*100)^2 and hostile(u) and not hit[u.ParentActor:GetAddress()] then
            local d=math.sqrt(d2)/100
            hit[u.ParentActor:GetAddress()]=true
            u.ParentActor:ApplyHit(damage*cfg.splashFraction*(1-d/cfg.bmlSplash),pawn.t_PlayerGameUnitRef)
        end
    end
end
local function boost(m)
    -- Apply a single boost after launch, even if the motor starts a few ticks late.
    local a,profile=m.actor,cfg.profiles[m.kind]
    local speed=field(a,"p_CurrentForwardSpeed")
    if type(speed)=="number" and speed>100 then
        m.boosted=pcall(write,a,"p_CurrentForwardSpeed",speed*profile.speed)
    end
    if valid(m.movement) then
        local v=m.movement.Velocity
        if v and length(vec(v))>100 then
            local f=profile.speed
            local ok=pcall(write,m.movement,"Velocity",{X=v.X*f,Y=v.Y*f,Z=v.Z*f})
            m.boosted=ok or m.boosted
        end
    end
end
local function tune(m,t)
    local a,profile=m.actor,cfg.profiles[m.kind]
    m.started=t
    m.movement=field(a,"ProjectileMovement")
    if valid(m.movement) then
        scaled(m.movement,"MaxSpeed",profile.speed)
        scaled(m.movement,"HomingAccelerationMagnitude",profile.input or cfg.accelScale)
    end
    scaled(a,"l_MaxSpeed",profile.speed)
    scaled(a,"VariableLaunchSpeed",profile.speed)
    local ok,life=pcall(function() return a:GetLifeSpan() end)
    local missile=m.kind=="missile" or m.kind=="bml"
    if missile or (ok and type(life)=="number" and life>0 and life<profile.life) then
        a:SetLifeSpan(m.life or profile.life)
    end
    local timer=field(a,"MissileLifetime")
    if type(timer)=="number" and (missile or (timer>=1 and timer<profile.life)) then
        pcall(write,a,"MissileLifetime",m.life or profile.life)
    end
    scaled(a,"MissileDetonationRadius",profile.fuse)
    scaled(a,"BlastRadius",cfg.blastScale)
    if m.kind=="bomb" then
        scaled(a,"w_BaseDamage",cfg.bombDamage)
    elseif m.kind=="bml" then
        scaled(a,"g_BaseDamage",cfg.bmlDamage)
    elseif m.kind=="rocket" then
        scaled(a,"g_BaseDamage",cfg.rocketDamage)
    end
    for _,k in ipairs({"BombInterpSpeed","GuidanceFactor","l_Turn speed","l_YawSpeed"}) do
        scaled(a,k,profile.guidance or cfg.guidanceScale)
    end
    for _,k in ipairs({"MissileInputMultiplier","l_PitchInterpSpeed","l_YawInterpSpeed"}) do
        scaled(a,k,profile.input or cfg.accelScale)
    end
    for _,k in ipairs({"ConeAngle","LockOnAngle"}) do
        local n=field(a,k)
        if n~=wider(n) then pcall(write,a,k,wider(n)) end
    end
    once(m.kind,"Player projectile detected: "..nameOf(a))
end
local function playerPod(o)
    if not valid(o) then return false end
    return same(pods[o:GetAddress()],o)
end
local function flight(m,t,dt)
    local a=m.actor
    if not valid(a) then return true end
    if not m.started then
        local inst=a.Instigator
        local owned=m.rack or same(inst,pawn) or same(field(a,"g_Owner"),pawn.t_PlayerGameUnitRef)
            or same(a:GetOwner(),pawn)
        if not owned and m.kind=="bml" then
            owned=playerPod(inst) or playerPod(a:GetOwner()) or playerPod(field(a,"g_Owner"))
        end
        if not owned then
            m.wait=m.wait+dt
            return m.wait>1
        end
        local launched=field(a,"s_launched")
        if launched==false or (m.kind=="bomb" and field(a,"IsReleased")==false) then return end
        if launched==nil and valid(a:GetAttachParentActor()) then return end
        tune(m,t)
    end
    if t-m.started>(m.life or math.max(100,cfg.profiles[m.kind].life)) then return true end
    if not m.boosted and t-m.started<1 then boost(m) end
    if m.kind=="bml" then
        if not m.unit and m.retry and t<m.retry then return end
        if m.lastTick and m.previous and dot(m.previous,m.previous)>(cfg.distantBml*100)^2 then
            if t-m.lastTick+0.00001<cfg.distantInterval then return end
            dt=math.min(0.1,t-m.lastTick)
        end
        m.lastTick=t
    end
    local pos=a:K2_GetActorLocation()
    if m.fallback and t-m.started<0.5 then
        local native=projectileTarget(a)
        if native then
            if not same(native,m.unit) then release(m) end
            m.unit,m.fallback=native,false
        end
    end
    if not hostile(m.unit) then
        -- Coast through a short loss of targetability. No bursts while coasting.
        if enemy(m.unit) and m.lastSeen and t-m.lastSeen<=cfg.retention and m.previous then
            local elapsed=t-m.lastSeen
            local shift=advance(vec(pos),m.lastShotPos,-1)
            if length(shift)<200000*elapsed+5000 then
                local estimate=advance(advance(m.previous,m.velocity,elapsed),shift,-1)
                m.coasting=true
                steer(m,estimate,dt)
                return
            end
        end
        if not m.retry or t>=m.retry then pick(m,pos,t) end
    end
    if not hostile(m.unit) then return end
    if m.coasting then m.previous,m.lastPos,m.coasting=nil,nil,nil end
    motion(m,m.unit.ParentActor,t)
    m.lastShotPos=vec(pos)
    local r=advance(m.lastPos,m.lastShotPos,-1)
    if m.kind=="bml" and not m.burst and closest(m.previous,r)<=cfg.bmlFuse*100 then
        m.burst=true
        burst(m,t)
    end
    if t-m.started>=0.04 then steer(m,r,dt) end
    m.previous=r
end
local function track(a,rack)
    if not valid(a) then return end
    local class=nameOf(a)
    local kind=kinds[class]
    if not kind then return end
    local key=a:GetAddress()
    if not shots[key] or not valid(shots[key].actor) then
        local life
        if kind=="missile" or kind=="bml" then
            life=cfg.missileLife[class:sub(1,-3)]
            if type(life)~="number" or not (life>0 and life<math.huge) then life=cfg.profiles[kind].life end
        end
        shots[key]={actor=a,kind=kind,wait=0,life=life}
    end
    if rack then shots[key].rack=true end
end
local function racks()
    for id,pod in pairs(pods) do if not valid(pod) then pods[id]=nil end end
    for i=1,4 do
        pawn["WeaponArray"..i]:ForEach(function(_,ref)
            local w=ref:get()
            if not valid(w) then return end
            if nameOf(w)=="WeaponBase_BMLAA_C" then
                pods[w:GetAddress()]=w
                local pod=field(w,"SalvoRef")
                if valid(pod) then
                    pods[pod:GetAddress()]=pod
                    -- Leave timing, ammo consumption and firing input with the game.
                    if pod.w_Firing==false and type(pod.w_SalvoProjectileCount)=="number" then
                        if pod.w_SalvoProjectileCount~=cfg.bmlCount then
                            pod.w_SalvoProjectileCount=cfg.bmlCount
                        end
                        if type(pod.w_FireDelay)=="number" and pod.w_FireDelay>cfg.bmlInterval then
                            pod.w_FireDelay=cfg.bmlInterval
                        end
                        once("pod","BML-U pod count: "..tostring(pod.w_SalvoProjectileCount))
                    end
                end
            else
                track(field(w,"MissileRef"),true)
            end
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
    -- Cap positive numeric countdowns only. Boolean lock state stays native.
    for _,k in ipairs({"LockonCooldown","t_TargettingSystemCooldown"}) do
        local remaining=field(p,k)
        local last=cooldowns[k]
        cooldowns[k]=type(remaining)=="number" and remaining or nil
        if type(remaining)=="number" and type(last)=="number" and remaining<last
            and remaining>cfg.lockCooldown and remaining<=5 then
            if pcall(write,p,k,cfg.lockCooldown) then once(k,"Capped "..k) end
        end
    end
    if t>=nextRack then
        nextRack=t+0.10
        local ok,err=pcall(racks)
        if not ok then once("racks","Rack check failed: "..tostring(err)) end
    end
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
