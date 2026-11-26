"""Try the receptionist in a terminal: python3 -m receptionist"""
from . import Receptionist

bot = Receptionist()
print("[Text simulation. Sample data. Not a real call.]\n")
print("Receptionist:", bot.start())
while not bot.done:
    try:
        line = input("\nYou: ")
    except EOFError:
        break
    print("\nReceptionist:", bot.reply(line))
print("\n" + bot.summary_text())
