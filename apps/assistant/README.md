# Diamond AI chat

A J36 Ultra Home tile for text chats with Claude, Mistral, OpenAI, Gemini, Grok,
OpenRouter or an OpenAI-compatible server of your own.

1. Connect to Wi-Fi and check the date and time in Settings.
2. Make a folder named `ai` on the DIAMOND drive and create `keys.txt` in it.

   ```text
   claude = your-key
   mistral = your-key
   openai = your-key
   gemini = your-key
   grok = your-key
   openrouter = your-key
   custom.url = http://192.168.1.20:11434/v1
   ```

3. Eject the drive and open **AI chat**. Delete `keys.txt` from the drive
   after the app confirms that it copied the keys.

Services need an API key. A chat subscription may not include API use, so set
a spending limit with the service first. Keys stay unencrypted in the
app's private storage. Anyone with full access to the device can read them.
Chats are sent to the selected service and are not saved on the device.
Closing the app clears them.

| Button | Writing | Reading |
| --- | --- | --- |
| A | Type the selected key | Write a message |
| X | Delete | New chat |
| Y | Space | Choose a model |
| Start | Send | |
| L1 / R1 | Scroll | Scroll |
| B | Hide keyboard | Back, or stop a reply |

A USB keyboard also works. Plain HTTP is limited to private network addresses.
Run the tests with `python3 -m unittest test_assistant` in this folder.
