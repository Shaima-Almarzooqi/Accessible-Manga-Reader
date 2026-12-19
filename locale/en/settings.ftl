settings-settings = Settings
settings-ai-service = AI &service:
settings-endpoint-url-only-openai = &Endpoint URL (only for an OpenAI-compatible service):
settings-endpoint-preset = Endpoint p&reset:
settings-choose-fill-url = (choose to fill in the URL)
settings-model = &Model:
settings-refresh-model-list-from = Refresh model &list from service
settings-api-keys-service-when =
    API &keys for this service. When a key runs out of quota the next one is used automatically. Keys from the same project share one quota, so only keys from separate projects add capacity:
settings-model-renewed = { $old } has a newer model that does not cost more. From now on that is used: { $new }.
settings-test-model = C&heck that this model can see
settings-testing-model = Asking the model, please wait...
settings-test-model-title = Check that this model can see
settings-model-sees = { $model } can see: it read a number from a picture.
settings-model-never-tried = How well it tells a story was never tried.
settings-model-blind = { $model } did not read the number in a picture, so it cannot see a comic either. It would make up what is in it. Choose another model.
settings-model-no-answer = { $model } did not answer, so it is not known whether it can see. { $error }
settings-add-key = &Add a key
settings-edit-selected-key = Ed&it the selected key
settings-remove-selected-key = Remo&ve the selected key
settings-how-many-keys-saved = How man&y keys are saved
settings-test-these-keys = &Test these keys
settings-pages-per-request = &Pages per request:
settings-pace = &Faster or cheaper:
settings-pace-usual = As usual
settings-pace-faster = Faster answers, for more money (Gemini, OpenAI and Claude Opus)
settings-pace-cheaper = Slower answers, for less money (Gemini)
settings-delay-between-requests-seconds = &Delay between requests in seconds:
settings-ai-engine = AI engine
settings-output-language-choose-or = &Output language (choose one, or type any other):
settings-new-books-are-told = New books are &told:
settings-check-texts = C&heck the text beside all the pictures when it is there
settings-verbosity = &Verbosity:
settings-concise = Concise
settings-detailed = Detailed
settings-extensive-maximum-detail = Extensive (maximum detail)
settings-comic-type = &Comic type:
settings-manga-japanese-right-left = Manga (Japanese, right to left)
settings-manhwa-or-manhua-korean = Manhwa or Manhua (Korean/Chinese, left to right)
settings-webtoon-vertical-scroll = Webtoon (vertical scroll)
settings-western-comic-left-right = Western comic (left to right)
settings-custom-instructions-comic-type =
    Custom &instructions for this comic type (optional, applied to every book of this type):
settings-reader-displays = Reader displays:
settings-entire-book-as-document = The entire book as one document
settings-page-at-time = One page at a time
settings-panel-at-time = One panel at a time
settings-show-reading-options-before = Sho&w reading options before processing a book
settings-show-panel-numbers-positions = Show panel &numbers and positions in the reader text
settings-show-page-at-time = Show one &page at a time in the processing window
settings-save-detailed-log = Save a detailed &log
settings-open-log-folder = Open the log &folder
settings-check-updates-when-app = Check for &updates when the app starts
settings-include-beta-versions = Include &beta versions
settings-general = General
settings-series-with-character-bank =
    &Series with a character bank. Every book in a series uses its bank:
settings-characters-selected-series = &Characters in the selected series...
settings-books-selected-series = &Books in the selected series...
settings-add-series = &Add a series...
settings-rename-selected-series = Rena&me the selected series...
settings-remove-selected-series = &Remove the selected series
settings-ok = OK
settings-series-line =
    { $name }, { $characters } { $characters ->
        [one] character
       *[other] characters
    }, { $pictures } { $pictures ->
        [one] picture
       *[other] pictures
    }
settings-choose-series-from-list = Choose a series from the list first.
settings-series-name = Series name:
settings-add-series-title = Add a series
settings-already-here = { $name } is already here.
settings-rename-series = Rename a series
settings-remove-character-bank-pictures =
    Remove the character bank for { $name }? The pictures saved with it are deleted.
settings-remove-series = Remove a series
settings-logs = The logs are in { $folder }
settings-log-folder = Log folder
settings-found-environment = { $saved }. Found in the environment: { $join }
settings-ending = , ending { $end }
settings-from-environment-variable = From the environment variable { $key_variable }{ $ending }
settings-paste-key = Paste one key:
settings-add-key-title = Add a key
settings-choose-key-from-list = Choose a key from the list first.
settings-key-already-list = That key is already { $describe } in the list.
settings-edit-key = Edit a key
settings-edit-key-label = Edit the key:
settings-key-cannot-empty-use = A key cannot be empty. Use Remove to take it out of the list.
settings-remove-key = Remove a key
settings-remove = Remove { $described }?
settings-keys-saved = Keys saved: { $counts_text }
settings-keys-saved-title = Keys saved
settings-test-these-keys-title = Test these keys
settings-refresh-model-list = Refresh model list
settings-found-models-service-model =
    Found { $models ->
        [one] { $models } model
       *[other] { $models } models
    } for this service. The model box now lists them.
settings-must-number-between = { $name } must be a number between { $minimum } and { $maximum }.
settings-pages-per-request-title = Pages per request
settings-delay-between-requests = Delay between requests
settings-service-needs-endpoint-url =
    This service needs an endpoint URL. Choose a preset or type the address, for example https://api.groq.com/openai/v1
settings-none = none
