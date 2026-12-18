speech-minute = a minute
speech-minutes = { $minutes } minutes
speech-hours = { $hours } hours
speech-saving-as-audio = Saving { $title } as audio
speech-kokoro-generating-audio-on =
    Kokoro is generating the audio on this computer. You can carry on using the app while it works, and stop it at any point. When you stop, you can save the parts completed in order.
speech-gemini-generating-audio-through =
    Gemini is generating the audio through the API. You can carry on using the app while it works, and stop it at any point. When you stop, you can save the parts completed in order.
speech-progress = &Progress:
speech-stop = &Stop
speech-about-left = About { $describe } left.
speech-saving-as-audio-percent = Saving { $title } as audio - { $percent } percent
speech-stopped-no-completed-audio = Stopped. No completed audio was saved.
speech-stopped-saved-completed-audio =
    Stopped. Saved { $duration_label } of completed audio to { $path }
speech-finished-saved-audio = Finished. Saved { $duration_label } of audio to { $path }
speech-about-seconds =
    about { $rounded } { $rounded ->
        [one] second
       *[other] seconds
    }
speech-about-minutes =
    about { $minutes } { $minutes ->
        [one] minute
       *[other] minutes
    }
speech-save-audio-parts-have =
    Save the audio parts that have finished in their original order?

    Saving keeps the completed beginning of the chosen book or page range. Stopping without saving leaves the destination unchanged.
speech-stop-saving-audio = Stop saving audio
speech-save-completed-audio = &Save completed audio
speech-stop-without-saving = Stop &without saving
speech-keep-generating = &Keep generating
speech-stopping-completed-audio-will = Stopping. Completed audio will be saved.
speech-stopping-without-saving-completed = Stopping without saving completed audio.
speech-stopping = Stopping...
speech-audio-still-being-stopped =
    Audio is still being stopped. Close this window while it finishes?
speech-close-audio-progress = Close audio progress
speech-fuller-voice = Fuller voice
speech-built-long-books = Built for long books
speech-how-i-sound-street =
    This is how I sound. A street at dusk, with two characters facing each other.
speech-gemini-sent-back-something = Gemini sent back something unexpected.
speech-gemini-sent-words-back =
    Gemini sent words back instead of speech. This happens now and then, and trying again usually works.
speech-copy-app-cannot-save = This copy of the app cannot save MP3 files.
speech-previewing-voice-uses-gemini =
    previewing a voice uses Gemini, so a Gemini API key is needed in Settings.
speech-gemini-would-not-accept =
    Gemini would not accept the request. Check that your API key is correct and that it can use the chosen voice model.
speech-voice-model-not-available =
    This voice model is not available on your API key. Choose another voice model in Settings.
speech-todays-gemini-limit-has =
    Today's Gemini limit has been used up, so nothing more can be read aloud today. It resets at midnight Pacific time.
speech-gemini-limiting-how-often = Gemini is limiting how often it will answer.
speech-gemini-busy-waiting-seconds = Gemini is busy. Waiting { $wait } seconds, then carrying on.
speech-gemini-would-not-answer = Gemini would not answer just then.
speech-part-could-not-read = Part { $index } could not be read aloud: { $error }
speech-gemini-kept-refusing-so =
    Gemini kept refusing, so the audio was not finished. A free Gemini account only allows a few requests a minute. Waiting a while, or choosing fewer pages, usually works.
speech-part-could-not-read-aloud = Part { $index } could not be read aloud.
speech-there-no-processed-pages = There are no processed pages in that range to read.
speech-getting-ready-read = Getting ready to read.
speech-kokoro-stopped-unexpectedly = Kokoro stopped unexpectedly.
speech-kokoro-could-not-generate = Kokoro could not generate the audio: { $error }
speech-kokoro-returned-audio-inconsistent = Kokoro returned audio in inconsistent formats.
speech-percent-read = { $index } percent read.
speech-saving-completed-audio = Saving the completed audio.
speech-kokoro-did-not-generate = Kokoro did not generate any audio.
speech-saving-audio-file = Saving the audio file.
speech-reading-book-aloud-uses =
    Reading a book aloud uses Gemini, so a Gemini API key is needed in Settings, even if you use another service for the pages themselves.
speech-starting-read = Starting to read.
speech-percent-done = { $done } percent read.
speech-some-parts-could-not = Some parts could not be read aloud.
speech-gemini-did-not-generate = Gemini did not generate any audio.
speech-download-was-cancelled = The download was cancelled.
speech-kokoro-model-voice-files =
    The Kokoro model and voice files could not be downloaded: { $error }
speech-kokoro-model-file-was = A Kokoro model file was incomplete. Try the download again.
speech-kokoro-model-file-did =
    A Kokoro model file did not pass verification. Try the download again.
speech-kokoros-model-files-have = Kokoro's model files have not been downloaded yet.
speech-kokoro-could-not-load = Kokoro could not load its speech model: { $error }
speech-kokoro-could-not-prepare = Kokoro could not prepare the selected text: { $error }
speech-kokoro-returned-audio-at = Kokoro returned audio at inconsistent sample rates.
speech-kokoro-could-not-generate-selected = Kokoro could not generate the selected audio: { $error }
speech-packaged-speech-frontend-returned = The packaged speech frontend returned no output.
