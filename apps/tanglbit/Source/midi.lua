local sound = playdate.sound

local function readVariableLength(data, cursor)
    local value = 0
    for _ = 1, 4 do
        local byte = assert(data:byte(cursor), "Truncated MIDI event")
        cursor = cursor + 1
        value = (value << 7) | (byte & 0x7f)
        if byte < 0x80 then
            return value, cursor
        end
    end
    error("Invalid MIDI variable-length field")
end

-- Read the note events of a fixed-tempo MIDI file. The probe uses the two
-- square voices, triangle, and noise on MIDI channels 1, 2, 3, and 10.
function tanglbitMidiSequence(data)
    assert(data:sub(1, 4) == "MThd", "Missing MIDI header")
    local headerSize = string.unpack(">I4", data, 5)
    local format, trackCount, ticksPerQuarter = string.unpack(">I2I2I2", data, 9)
    assert(headerSize >= 6 and format <= 1, "Expected a format 0 or 1 MIDI file")
    assert(ticksPerQuarter > 0 and ticksPerQuarter < 0x8000, "Expected MIDI tick timing")
    local tempo
    local sequence = sound.sequence.new()
    local instruments = {
        [0] = { waveform = sound.kWaveSquare, volume = 0.18 },
        [1] = { waveform = sound.kWaveSquare, volume = 0.10 },
        [2] = { waveform = sound.kWaveTriangle, volume = 0.15 },
        [9] = { waveform = sound.kWaveNoise, volume = 0.07 },
    }
    local tracks = {}
    local fileCursor = 9 + headerSize
    for _ = 1, trackCount do
        assert(data:sub(fileCursor, fileCursor + 3) == "MTrk", "Missing MIDI track")
        local size, start = string.unpack(">I4", data, fileCursor + 4)
        local events = data:sub(start, start + size - 1)
        assert(#events == size, "Truncated MIDI track")
        fileCursor = start + size

        local cursor, tick, runningStatus = 1, 0, nil
        local active = {}
        while cursor <= #events do
            local delta
            delta, cursor = readVariableLength(events, cursor)
            tick = tick + delta
            local status = assert(events:byte(cursor), "Missing MIDI event")
            if status >= 0x80 then
                cursor = cursor + 1
            else
                status = assert(runningStatus, "Missing MIDI running status")
            end

            if status == 0xff then
                local kind = assert(events:byte(cursor), "Missing MIDI metadata type")
                local length
                length, cursor = readVariableLength(events, cursor + 1)
                assert(cursor + length - 1 <= #events, "Truncated MIDI metadata")
                if kind == 0x51 then
                    assert(length == 3, "Invalid MIDI tempo")
                    local value = string.unpack(">I3", events, cursor)
                    assert(value > 0 and (tick == 0 or value == (tempo or 500000)),
                        "Expected a fixed MIDI tempo")
                    tempo = value
                end
                cursor = cursor + length
                runningStatus = nil
            else
                assert(status < 0xf0, "Unsupported MIDI system event")
                runningStatus = status
                local command, channel = status & 0xf0, status & 0x0f
                local size = (command == 0xc0 or command == 0xd0) and 1 or 2
                local note, velocity = events:byte(cursor, cursor + size - 1)
                assert(cursor + size - 1 <= #events, "Truncated MIDI channel event")
                cursor = cursor + size
                local voice = instruments[channel]
                if voice and (command == 0x90 or command == 0x80) then
                    local key = channel * 128 + note
                    if command == 0x90 and velocity > 0 then
                        active[key] = { start = tick, velocity = velocity / 127 }
                    elseif active[key] then
                        local entry = active[key]
                        if not tracks[channel] then
                            local synth = sound.synth.new(voice.waveform)
                            synth:setVolume(voice.volume)
                            synth:setRelease(0.02)
                            tracks[channel] = sequence:addTrack()
                            tracks[channel]:setInstrument(synth)
                        end
                        tracks[channel]:addNote(
                            entry.start, note, math.max(1, tick - entry.start), entry.velocity
                        )
                        active[key] = nil
                    end
                end
            end
        end
    end

    sequence:setTempo(ticksPerQuarter * 1000000 / (tempo or 500000))
    assert(sequence:getLength() > 0, "The score has no notes on the probe's MIDI channels")
    return sequence
end
