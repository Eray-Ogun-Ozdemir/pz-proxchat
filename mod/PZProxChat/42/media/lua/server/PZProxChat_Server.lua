-- PZ Prox Chat: oyuncu konumlarini Discord botunun okuyacagi bir JSON dosyasina yazar.
--
-- Dosya: ~/Zomboid/Lua/pzproxchat_positions.json
-- Sadece sunucu surecinde calisir (co-op "Host" ile acilan sunucu dahil).

if not isServer() then return end

local FILE_NAME = "pzproxchat_positions.json"
local INTERVAL_MS = 1000 -- kac milisaniyede bir yazilsin

local lastWriteMs = 0
local seq = 0

local function nowMs()
    if getTimestampMs then
        return getTimestampMs()
    end
    return os.time() * 1000
end

-- JSON string kacisi: ters bolu, tirnak ve kontrol karakterleri
local function jsonString(value)
    local s = tostring(value or "")
    s = string.gsub(s, "\\", "\\\\")
    s = string.gsub(s, "\"", "\\\"")
    s = string.gsub(s, "%c", " ")
    return "\"" .. s .. "\""
end

-- Sayiyi 1 ondalik basamaga yuvarla
local function jsonNumber(n)
    n = tonumber(n) or 0
    return tostring(math.floor(n * 10 + 0.5) / 10)
end

local function buildJson()
    local entries = {}
    local players = getOnlinePlayers()
    if players then
        for i = 0, players:size() - 1 do
            local p = players:get(i)
            if p then
                entries[#entries + 1] = "{"
                    .. "\"name\":" .. jsonString(p:getUsername()) .. ","
                    .. "\"x\":" .. jsonNumber(p:getX()) .. ","
                    .. "\"y\":" .. jsonNumber(p:getY()) .. ","
                    .. "\"z\":" .. jsonNumber(p:getZ()) .. ","
                    .. "\"dead\":" .. tostring(p:isDead() == true)
                    .. "}"
            end
        end
    end
    seq = seq + 1
    return "{\"version\":1,\"seq\":" .. tostring(seq)
        .. ",\"players\":[" .. table.concat(entries, ",") .. "]}"
end

local function writePositions()
    local writer = getFileWriter(FILE_NAME, true, false)
    if not writer then return end
    writer:write(buildJson())
    writer:close()
end

local function onTick()
    local now = nowMs()
    if now - lastWriteMs < INTERVAL_MS then return end
    lastWriteMs = now
    local ok, err = pcall(writePositions)
    if not ok then
        print("[PZProxChat] konum yazilamadi: " .. tostring(err))
    end
end

Events.OnTick.Add(onTick)
print("[PZProxChat] yuklendi, konumlar " .. FILE_NAME .. " dosyasina yaziliyor")
