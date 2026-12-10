-- WORLDIFACT's bounded WorldBlueprint is carried as data in the place file.
-- Its objects form an editable, non-colliding miniature on the lookout table.
local data = game:GetService("ReplicatedStorage"):WaitForChild("WorldBlueprint").Value
if data == "null" then return end
local blueprint = game:GetService("HttpService"):JSONDecode(data)
local exhibition = Instance.new("Model")
exhibition.Name = blueprint.title
exhibition.Parent = workspace
for _, object in ipairs(blueprint.objects) do
    local model = Instance.new("Model")
    model.Name = object.name
    model.Parent = exhibition
    local pose = CFrame.new(object.x * 0.21, 3.1, object.z * 0.21) * CFrame.Angles(0, math.rad(-object.rotation), 0)
    local tint = Color3.fromHex(object.color)
    local function part(name, x, y, z, w, h, d, shape, color)
        local p = Instance.new("Part")
        p.Name, p.Anchored, p.CanCollide = name, true, false
        p.CanTouch = false
        p.Shape, p.Color = shape or Enum.PartType.Block, color or tint
        p.Size = Vector3.new(w, h, d) * object.scale
        p.CFrame = pose * CFrame.new(x * object.scale, y * object.scale, z * object.scale)
        p.Parent = model
    end
    if object.kind == "tree" then
        part("Trunk", 0, 0.5, 0, 0.32, 1, 0.32, nil, Color3.fromRGB(100, 68, 43))
        part("Crown", 0, 1.4, 0, 1.4, 1.6, 1.4, Enum.PartType.Ball)
    elseif object.kind == "rover" then
        part("Cab", 0, 0.55, 0, 1.3, 0.65, 1.8)
        for _, x in ipairs({-0.7, 0.7}) do
            for _, z in ipairs({-0.6, 0.6}) do
                part("Wheel", x, 0.33, z, 0.3, 0.62, 0.62, Enum.PartType.Cylinder, Color3.fromRGB(40, 45, 50))
            end
        end
    elseif object.kind == "solar-array" then
        part("Post", 0, 0.45, 0, 0.25, 0.9, 0.25)
        part("Panel", 0, 1, 0, 2.2, 0.15, 1.2)
    elseif object.kind == "rock" then
        part("Boulder", 0, 0.45, 0, 1.6, 1.1, 1.3, Enum.PartType.Ball)
    elseif object.kind == "habitat" then
        part("Habitat", 0, 0.55, 0, 2, 1.1, 1.5)
        part("Dome", 0, 1.1, 0, 1.9, 0.8, 1.4, Enum.PartType.Ball)
    else
        part(object.kind, 0, 0.9, 0, 0.9, 1.8, 0.8)
    end
end
