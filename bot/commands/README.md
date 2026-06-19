Commands folder. Each documented command can be added as a module. This scaffold loads a pre-defined list of commands from `commands_list.txt` and registers prefix commands that call either implemented handlers in this folder or return a stub response.

To add a new command implementation, create a module named after the command (e.g., `ping.py`) and implement `async def setup(bot)` which registers the command.
