-- Run with Lune 0.11.2. The real XML instances, Luau source and handlers are used.
-- Touch and player events are driven locally; Studio physics/rendering are separate.
local fs = require("@lune/fs")
local rbx = require("@lune/roblox")
local luau = require("@lune/luau")
local process = require("@lune/process")
local filename = process.args[1] or "public/experiments/lighthouse/lighthouse-island.rbxlx"
local raw = fs.readFile(filename)
local place = rbx.deserializePlace(raw)
assert(rbx.deserializePlace(rbx.serializePlace(place, true)):GetService("Workspace"))
local scene = place:GetService("Workspace")
local map = scene:FindFirstChild("Lighthouse Course")
assert(map.Start:IsA("SpawnLocation") and map.Start.Neutral)
local server = place:GetService("ServerScriptService")
for _, entry in place:GetDescendants() do
    if entry:IsA("LuaSourceContainer") then assert(#luau.compile(entry.Source) > 0) end
end
assert(scene.Island.Meadow.CanCollide and scene.Island.Lighthouse.Lantern.Material == rbx.Enum.Material.Neon)
local data = place:GetService("ReplicatedStorage").WorldBlueprint.Value
if data ~= "null" then
    local serde = require("@lune/serde")
    local expected = serde.decode("json", data)
    local http = {JSONDecode = function(_, text) return serde.decode("json", text) end}
    luau.load(server.BlueprintScenery.Source, {environment = {
        workspace = scene, Instance = rbx.Instance, CFrame = rbx.CFrame,
        Vector3 = rbx.Vector3, Color3 = rbx.Color3, Enum = rbx.Enum,
        game = {GetService = function(_, name)
            if name == "HttpService" then return http end
            return {WaitForChild = function() return {Value = data} end}
        end},
    }})()
    local exhibit = scene:FindFirstChild(expected.title)
    assert(#exhibit:GetChildren() == #expected.objects)
    for _, object in expected.objects do
        assert(#exhibit:FindFirstChild(object.name):GetChildren() > 0)
    end
end
local function signal()
    local callbacks = {}
    return {
        Connect = function(_, fn) table.insert(callbacks, fn) end,
        fire = function(_, ...) for _, fn in callbacks do fn(...) end end,
    }
end
local course = {}
function course:FindFirstChild(name) return self[name] end
for _, pad in map:GetChildren() do
    if pad.Name ~= "Trail marker" then
        local pos = pad.CFrame.Position
        assert(pad.Anchored and pad.CanCollide and pad.CanTouch)
        assert((pos.X/49)^2 + (pos.Z/44)^2 < 1 and math.abs(pos.Y - 1.35) < 0.001)
        course[pad.Name] = {CFrame = pad.CFrame, Touched = signal()}
    end
end
local players = {PlayerAdded = signal(), PlayerRemoving = signal()}
function players:GetPlayers() return {} end
function players:GetPlayerFromCharacter(model) return model.player end
local restart = {OnServerEvent = signal()}
local rules = luau.load(server.RaceRules.Source)()
local function child(value)
    return {WaitForChild = function() return value end}
end
luau.load(server.Course.Source, {environment = {
    game = {GetService = function(_, name) return if name == "Players" then players else child(restart) end},
    workspace = child(course), script = {Parent = child(server.RaceRules)},
    require = function(object) assert(object == server.RaceRules) return rules end,
    Vector3 = rbx.Vector3, task = {spawn = function(fn, ...) fn(...) end},
}})()
local function join()
    local p = {CharacterAdded = signal()}
    function p:SetAttribute(name, val) self[name] = val end
    function p:GetAttribute(name) return self[name] end
    players.PlayerAdded:fire(p)
    local c = {player=p}
    function c:WaitForChild() return true end
    function c:FindFirstChildOfClass() return {Health=100} end
    function c:PivotTo(frame) self.frame = frame end
    p.Character = c
    p.CharacterAdded:fire(c)
    return p, {FindFirstAncestorOfClass = function() return c end}
end
local first, foot = join()
local other, otherFoot = join()
course.Checkpoint2.Touched:fire(foot)
course.Finish.Touched:fire(foot)
assert(first.CourseStage == 0)
for i = 1, 5 do
    course["Checkpoint" .. i].Touched:fire(foot)
    course["Checkpoint" .. i].Touched:fire(foot)
    assert(first.CourseStage == i and other.CourseStage == 0)
    first.CharacterAdded:fire(first.Character)
    assert(first.Character.frame == course["Checkpoint" .. i].CFrame + rbx.Vector3.new(0, 4, 0))
end
course.Finish.Touched:fire(foot)
assert(first.CourseStage == 6)
course.Checkpoint1.Touched:fire(otherFoot)
course.Restart.Touched:fire(foot)
assert(first.CourseStage == 0 and other.CourseStage == 1)
restart.OnServerEvent:fire(other)
assert(other.CourseStage == 0)
assert(first.Character.frame == course.Start.CFrame + rbx.Vector3.new(0, 4, 0))
print("Roblox XML round-trip, 4 Luau sources, course collision pads, five ordered touches, respawn, finish and both restart controls passed.")
