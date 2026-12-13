"""Is this a microphone button? Judged by what developers call it in the code, which is the same in every language.

Where the names come from, through AT-SPI: web pages give a button's id, class, tag and role description (Chrome and
Firefox); Qt and GTK 4 apps give an accessible id; GTK icon buttons give their icon's name."""
import re

BUTTON_ROLES = {"button", "push button", "toggle button"}
WRAPPERS = 3                    # how far up the button's own wrapper may carry the telling name
ICON_NODES = 4                  # how many children may be the icon

_MIC = {"mic", "mics", "microphone", "dictate", "dictation", "stt"}
_VOICE = {"voice", "speech"}    # need a word that makes it a control: "voice" alone is also a voice channel
_CONTROL = {"search", "button", "btn", "input", "icon", "record", "recorder", "toggle", "start", "mode", "to", "text",
            "recognition", "typing", "composer"}
_NOT_IT = {"settings", "setting", "options", "select", "selector", "device", "devices", "volume", "close", "help", "tts",
           "menu", "channel", "message", "messages", "mail", "permission", "over"}
_ATTRIBUTES = ("id", "class", "tag", "roledescription")


def is_mic_identity(identity):
    """`identity`: code names, space separated: "voice-search-button", "MicButton btn"."""
    return any(_is_mic_token(token) for token in identity.split())


def _is_mic_token(token):
    words = {word.lower() for word in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", token)}
    if words & _NOT_IT or "texttospeech" in re.sub(r"\W|_", "", token).lower():
        return False
    return bool(words & _MIC or words & _VOICE and words & _CONTROL)


def identity_of(button):
    """The code names of a button, of its icon, and of the wrappers that hold nothing but that button."""
    names = _names(button)
    for index in range(min(button.get_child_count(), ICON_NODES)):
        child = button.get_child_at_index(index)
        if child:
            names += _names(child) + _icon_names(child)
    node = button
    for _ in range(WRAPPERS):
        node = node.get_parent()
        if not node or _button_count(node) != 1:
            break
        names += _names(node)
    return " ".join(filter(None, names))


def _names(node):
    attributes = node.get_attributes() or {}
    return [attributes.get(key, "") for key in _ATTRIBUTES] + [node.get_accessible_id() or ""]


def _icon_names(node):
    """An image is often called after its file or icon: "audio-input-microphone-symbolic". A sentence is not a name."""
    name = node.get_name() or ""
    return [name] if node.get_role_name() in ("image", "icon") and " " not in name else []


def _button_count(node, depth=4):
    """Buttons under node, counted no further than 2."""
    count = 0
    for index in range(min(node.get_child_count(), 8)):
        child = node.get_child_at_index(index)
        if not child:
            continue
        if child.get_role_name() in BUTTON_ROLES:
            count += 1
        elif depth:
            count += _button_count(child, depth - 1)
        if count > 1:
            break
    return count
