speech-seconds =
    { $seconds ->
        [one] { $seconds } second
       *[other] { $seconds } seconds
    }
speech-minutes =
    { $minutes ->
        [one] { $minutes } minute
       *[other] { $minutes } minutes
    }
speech-hours = { $hours } hours
speech-saving-as-audio = Saving { $title } as audio
speech-kokoro-generating-audio-on =
    Kokoro is generating the audio on this computer. You can carry on using the app while it works, and stop it at any point. When you stop, you can save the parts completed in order.
speech-gemini-generating-audio-through =
    Gemini is generating the audio through the API. You can carry on using the app while it works, and stop it at any point. When you stop, you can save the parts completed in order.
speech-stop = &Stop
speech-about-left = About { $length } left.
speech-saving-as-audio-percent = Saving { $title } as audio - { $percent } percent
speech-stopped-no-completed-audio = Stopped. No completed audio was saved.
speech-stopped-saved-completed-audio =
    Stopped. Saved about { $length } of completed audio to { $path }
speech-saved-until-there = What was finished is saved: about { $length } of audio in { $path }
speech-other-name = It has another name, because { $name } is open in another program.
speech-finished-saved-audio = Finished. Saved about { $length } of audio to { $path }
speech-save-audio-parts-have =
    Save the audio parts that have finished in their original order?

    Saving keeps the completed beginning of the chosen book or page range. Stopping without saving leaves the destination unchanged.
speech-still-being-saved-quit =
    '{ $title }' is still being saved as audio. Quit anyway? Nothing of the recording is kept.
speech-stop-saving-audio = Stop saving audio
speech-save-completed-audio = &Save completed audio
speech-stop-without-saving = Stop &without saving
speech-keep-generating = &Keep generating
speech-stopping-completed-audio-will = Stopping. Completed audio will be saved.
speech-stopping-without-saving-completed = Stopping without saving completed audio.
speech-stopping = Stopping...
speech-how-i-sound-street =
    This is how I sound. A street at dusk, with two characters facing each other.
speech-gemini-sent-words-back =
    Gemini sent words back instead of speech. This happens now and then, and trying again usually works.
speech-gemini-busy-waiting-seconds = Gemini is busy. Waiting { $wait } seconds, then carrying on.
speech-there-no-processed-pages = There are no processed pages in that range to read.
speech-getting-ready-read = Getting ready to read.
speech-saving-completed-audio = Saving the completed audio.
speech-kokoro-did-not-generate = Kokoro did not generate any audio.
speech-saving-audio-file = Saving the audio file.
speech-reading-book-aloud-uses =
    Reading a book aloud uses Gemini, so a Gemini API key is needed in Settings, even if you use another service for the pages themselves.
speech-starting-read = Starting to read.
speech-percent-done = { $done } percent read.
speech-kokoro-model-voice-files =
    The Kokoro model and voice files could not be downloaded: { $error }
speech-kokoro-model-file-was = A Kokoro model file was incomplete. Try the download again.
speech-kokoro-model-file-did =
    A Kokoro model file did not pass verification. Try the download again.
speech-kokoros-model-files-have = Kokoro's model files have not been downloaded yet.
speech-kokoro-could-not-load = Kokoro could not load its speech model: { $error }
speech-kokoro-could-not-prepare = Kokoro could not prepare the selected text: { $error }
speech-kokoro-could-not-generate-selected = Kokoro could not generate the selected audio: { $error }
