-- Los avisos de Quarto (::: {.callout-note}) llegan al HTML como bloques sencillos con su tipo,
-- para que el diseño lo ponga el tema y no Bootstrap.
local function en_linea(x)
  local t = pandoc.utils.type(x)
  if t == "Inlines" then return x end
  if t == "Inline" then return pandoc.Inlines({x}) end
  if t == "Block" then
    if x.content and pandoc.utils.type(x.content) == "Inlines" then return x.content end
    return pandoc.utils.blocks_to_inlines({x})
  end
  if t == "Blocks" then return pandoc.utils.blocks_to_inlines(x) end
  return pandoc.Inlines(pandoc.utils.stringify(x))
end

local function en_bloques(x)
  local t = pandoc.utils.type(x)
  if t == "Blocks" then return x end
  if t == "Block" then return pandoc.Blocks({x}) end
  return pandoc.Blocks(x)
end

function Callout(el)
  local bloques = pandoc.List()
  if el.title and pandoc.utils.stringify(el.title) ~= "" then
    bloques:insert(pandoc.Div({pandoc.Plain(en_linea(el.title))}, pandoc.Attr("", {"aviso-titulo"})))
  end
  bloques:insert(pandoc.Div(en_bloques(el.content), pandoc.Attr("", {"aviso-texto"})))
  local id = el.attr and el.attr.identifier or ""
  return pandoc.Div(bloques, pandoc.Attr(id, {"aviso", "aviso-" .. tostring(el.type)}))
end
