local Players = game:GetService("Players")
local course = workspace:WaitForChild("Lighthouse Course")
local rules = require(script.Parent:WaitForChild("RaceRules"))
local restart = game:GetService("ReplicatedStorage"):WaitForChild("RestartCourse")
local lastRestart = {}

local function position(player, character)
    local stage = player:GetAttribute("CourseStage") or 0
    local pad = course.Start
    if stage > 0 then pad = course:FindFirstChild("Checkpoint" .. math.min(stage, 5)) end
    local root = character:WaitForChild("HumanoidRootPart", 5)
    if root and player.Character == character then
        character:PivotTo(pad.CFrame + Vector3.new(0, 4, 0))
    end
end

local function join(player)
    player:SetAttribute("CourseStage", 0)
    player.CharacterAdded:Connect(function(character) position(player, character) end)
    if player.Character then task.spawn(position, player, player.Character) end
end
Players.PlayerAdded:Connect(join)
for _, player in ipairs(Players:GetPlayers()) do join(player) end
Players.PlayerRemoving:Connect(function(player) lastRestart[player] = nil end)

local function onTouch(pad, action)
    pad.Touched:Connect(function(hit)
        local character = hit:FindFirstAncestorOfClass("Model")
        local player = character and Players:GetPlayerFromCharacter(character)
        local humanoid = character and character:FindFirstChildOfClass("Humanoid")
        if player and humanoid and humanoid.Health > 0 then action(player) end
    end)
end
for n = 1, 5 do
    onTouch(course["Checkpoint" .. n], function(player)
        local stage = player:GetAttribute("CourseStage") or 0
        local nextStage = rules.advance(stage, n)
        if nextStage ~= stage then player:SetAttribute("CourseStage", nextStage) end
    end)
end
onTouch(course.Finish, function(player)
    local stage = player:GetAttribute("CourseStage") or 0
    if rules.finish(stage) ~= stage then player:SetAttribute("CourseStage", 6) end
end)
local function startAgain(player)
    local t = os.clock()
    if lastRestart[player] and t - lastRestart[player] < 0.8 then return end
    lastRestart[player] = t
    player:SetAttribute("CourseStage", 0)
    if player.Character then position(player, player.Character) end
end
restart.OnServerEvent:Connect(startAgain)
onTouch(course.Restart, startAgain)
