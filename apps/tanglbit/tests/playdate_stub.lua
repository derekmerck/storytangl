-- Run the client in stock Lua. The host supplies the SDK's JSON and HTTP boundaries.
local pressed, crank, pending
screen = {}
kTextAlignment = {center = 0, right = 1}

local function noop() end
local function drawText(text)
    screen[text] = true
end

local function newConnection()
    local status, body, complete
    local function send(method, path, headers, payload)
        pending = function()
            status, body = sendRequest(method, path, headers["X-API-Key"], payload or "")
            complete()
        end
        return true
    end
    return {
        setConnectTimeout = noop,
        setRequestCallback = noop,
        setConnectionClosedCallback = noop,
        setRequestCompleteCallback = function(_, callback) complete = callback end,
        getBytesAvailable = function() return #body end,
        read = function()
            local chunk = body
            body = ""
            return chunk
        end,
        getResponseStatus = function() return status end,
        getError = noop,
        close = noop,
        post = function(_, ...) return send("POST", ...) end,
        get = function(_, ...) return send("GET", ...) end,
    }
end

playdate = {
    kButtonA = "A", kButtonB = "B", kButtonUp = "Up", kButtonDown = "Down",
    buttonJustPressed = function(button) return pressed == button end,
    getCrankTicks = function() return crank or 0 end,
    network = {http = {new = newConnection}},
    graphics = {
        clear = function() screen = {} end,
        drawText = drawText, drawTextAligned = drawText, drawTextInRect = drawText,
        drawLine = noop, fillRect = noop, setImageDrawMode = noop,
        setClipRect = noop, clearClipRect = noop,
        -- Approximate font metrics so passages exercise the client's scroll logic.
        getTextSizeForMaxWidth = function(text, width)
            return width, math.ceil(#text * 8 / width) * 20
        end,
    },
    file = {
        mkdir = noop,
        open = function() return {write = function(_, data) return #data end, close = noop} end,
    },
    datastore = {
        readImage = function() return {getSize = function() return 72, 72 end, draw = noop} end,
    },
}

function import(_) end

function tanglbitMidiSequence(_)
    return {getLength = function() return 1 end, setLoops = noop, play = noop}
end

-- Complete HTTP after update(), as the SDK does, and drain any follow-up reads.
function input(button, ticks)
    pressed, crank = button, ticks
    for _ = 1, 10 do
        playdate.update()
        pressed, crank = nil, nil
        if not pending then
            playdate.update()
            return
        end
        local reply = pending
        pending = nil
        reply()
    end
    error("TanglBit did not finish processing its requests")
end
