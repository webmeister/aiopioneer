"""aiopioneer response decoders for the media player screen."""

import time

from ..command_queue import CommandItem
from ..const import Zone
from ..params import AVRParams
from ..property_entry import AVRCommand, gen_response_property
from .code_map import CodeMapBase, CodeMapComplexMixin, CodeIntMap
from .response import Response

PLAYER_STATES = {
    "01": "idle",
    "02": "playing",
    "03": "paused",
    "06": "idle",
}

LINE_TYPES = {
    "00": "message",
    "01": "folder",
    "02": "file",
    "20": "title",
    "21": "artist",
    "22": "album",
    "23": "position",
    "26": "format",
    "27": "resolution",
    "28": "sampling_rate",
    "29": "bit_rate",
}


def screen_final_response(response: str) -> str | None:
    """Return the prefix of the last screen line announced by a GBP response."""
    lines = int(response[3:5])
    return f"GEP{lines:02}" if lines else None


def parse_position(value: str) -> int | None:
    """Return the playback position in seconds from [[h:]m:]s, or None."""
    parts = value.split(":")
    if not all(part.isdecimal() for part in parts):
        return None
    seconds = 0
    for part in parts:
        seconds = seconds * 60 + int(part)
    return seconds


class PlayerScreenItem(CodeIntMap):
    """Player screen item index."""

    friendly_name = "player screen item"
    base_property = "player"
    property_name = "item_index"
    value_min = 1
    value_max = 99999
    code_zfill = 5


# pylint: disable=abstract-method
class PlayerScreenLines(CodeMapComplexMixin, CodeMapBase):
    """Player screen line count."""

    friendly_name = "player screen lines"
    base_property = "player"

    @classmethod
    def decode_response(
        cls,
        response: Response,
        params: AVRParams,
    ) -> list[Response]:
        """Response decoder for player screen line count."""
        if int(response.code[:2]):
            return []
        cls.set_response_properties(response)
        return [response.clone(property_name="items", value={})]


class PlayerScreen(CodeMapComplexMixin, CodeMapBase):
    """Player screen."""

    friendly_name = "player screen"
    base_property = "player"

    @classmethod
    def decode_response(
        cls,
        response: Response,
        params: AVRParams,
    ) -> list[Response]:
        """Response decoder for player screen."""
        code = response.code
        cls.set_response_properties(response)
        return [
            response.clone(property_name="state", value=PLAYER_STATES.get(code[:2])),
            response.clone(property_name="screen_toplevel", value=code[3:4] == "0"),
            response.clone(property_name="screen_name", value=code[8:-1]),
        ]


class PlayerScreenIndexes(CodeMapComplexMixin, CodeMapBase):
    """Player screen item indexes."""

    friendly_name = "player screen indexes"
    base_property = "player"

    @classmethod
    def decode_response(
        cls,
        response: Response,
        params: AVRParams,
    ) -> list[Response]:
        """Response decoder for player screen item indexes."""
        code = response.code
        index_start = int(code[:5])
        index_end = int(code[5:-5])
        total = int(code[-5:])
        cls.set_response_properties(response)

        responses = []
        if index_start == 1:
            responses.append(response.clone(property_name="items", value={}))
        queue_commands = []
        if index_end < total:
            queue_commands.append(CommandItem("player_screen_page", index_end + 1))
        responses.append(
            response.clone(
                property_name="screen_index",
                value=index_start,
                queue_commands=queue_commands,
            )
        )
        return responses


class PlayerScreenLine(CodeMapComplexMixin, CodeMapBase):
    """Player screen line."""

    friendly_name = "player screen line"
    base_property = "player"

    @classmethod
    def decode_response(
        cls,
        response: Response,
        params: AVRParams,
    ) -> list[Response]:
        """Response decoder for player screen line."""
        code = response.code
        line_id = int(code[:2])
        line_type = LINE_TYPES.get(code[3:5])
        line_value = code[6:-1]
        cls.set_response_properties(response)

        if line_type in ["file", "folder"]:

            def add_item(response: Response) -> list[Response]:
                player = response.properties.player
                player.setdefault("items", {})[line_value] = {
                    "id": player["screen_index"] + line_id - 1,
                    "type": line_type,
                }
                response.update(clear_property=True)
                return [response]

            response.update(callback=add_item)
            return [response]
        if line_type == "position":
            return [
                response.clone(
                    property_name="position", value=parse_position(line_value)
                ),
                response.clone(property_name="position_updated", value=time.time()),
            ]
        if line_type in ["title", "artist", "album"]:
            return [response.clone(property_name=line_type, value=line_value)]
        return []


PROPERTIES_PLAYER = [
    gen_response_property(PlayerScreenLines, {Zone.ALL: "GBP"}),
    gen_response_property(PlayerScreen, {Zone.ALL: "GCP"}),
    gen_response_property(PlayerScreenIndexes, {Zone.ALL: "GDP"}),
    gen_response_property(PlayerScreenLine, {Zone.ALL: "GEP"}),
]

EXTRA_COMMANDS_PLAYER = [
    AVRCommand(
        "query_player_screen",
        {Zone.Z1: ["?GAP", "GBP"]},
        final_response=screen_final_response,
    ),
    AVRCommand(
        "player_screen_page",
        {Zone.Z1: ["GGP", "GBP"]},
        avr_args=[PlayerScreenItem],
        final_response=screen_final_response,
    ),
    AVRCommand(
        "player_screen_select",
        {Zone.Z1: ["GHP", "GBP"]},
        avr_args=[PlayerScreenItem],
        final_response=screen_final_response,
    ),
]
