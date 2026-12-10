-- Each player has independent progress and must cross the pads in order.
local Rules = {}
function Rules.advance(stage, pad)
    if stage < 5 and pad == stage + 1 then return pad end
    return stage
end
function Rules.finish(stage)
    if stage == 5 then return 6 end
    return stage
end
return Rules
