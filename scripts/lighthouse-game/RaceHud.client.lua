local player = game:GetService("Players").LocalPlayer
local restart = game:GetService("ReplicatedStorage"):WaitForChild("RestartCourse")
local hud = Instance.new("ScreenGui")
hud.Name = "LighthouseHUD"
hud.ResetOnSpawn = false
hud.Parent = player:WaitForChild("PlayerGui")
local function panel(class, position, size)
    local view = Instance.new(class)
    view.Position = position
    view.Size = size
    view.BackgroundColor3 = Color3.fromRGB(18, 50, 64)
    view.TextColor3 = Color3.fromRGB(255, 247, 215)
    view.Font = Enum.Font.GothamBold
    view.TextSize = 17
    view.Parent = hud
    return view
end
local status = panel("TextLabel", UDim2.fromOffset(14, 14), UDim2.fromOffset(265, 40))
local again = panel("TextButton", UDim2.fromOffset(14, 58), UDim2.fromOffset(135, 32))
again.Text = "Restart course"
again.Activated:Connect(function() restart:FireServer() end)
local function show()
    local stage = player:GetAttribute("CourseStage") or 0
    if stage == 6 then status.Text = "Lighthouse reached!  5 / 5"
    elseif stage == 5 then status.Text = "5 / 5  ·  Reach the finish"
    else status.Text = "Lighthouse trail  ·  " .. stage .. " / 5" end
end
player:GetAttributeChangedSignal("CourseStage"):Connect(show)
show()
