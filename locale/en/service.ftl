service-key-accepted = Key { $position }: accepted. { $detail }
service-key-not-accepted = Key { $position }: not accepted. { $detail }
service-model-start = the one to begin with: free, fast, and as accurate as the best
service-model-best = the best to read, and the dearest
service-model-accurate = nearly as accurate, for less
service-model-value = as accurate as the best, for little money
service-model-cheap = cheap; gets more wrong and leaves words out
service-model-free = free, but often full, and gets more wrong
service-model-credit = as accurate as the best, only with credit
service-model-open = the best open model
service-model-open-fast = the same, faster, for three times the price
service-declined-process-batch-pages = { $name } declined to process this batch of pages.
service-key-ending = Key { $position }, ending { $end }
service-key = Key { $position }
service-limiting-how-often-key =
    { $name } is limiting how often this key may be used right now. { $explanation }
service-request-failed-after-attempts =
    Request failed after { $attempts } attempts. Last error: { $problem }. Your progress is saved; use Process again to resume.
service-network-error = network error: { $error }. { $no_connection }
service-returned-unreadable-response = { $name } returned an unreadable response.
service-returned-empty-response = { $name } returned an empty response.
service-ran-out-its-token =
    { $name } ran out of its token allowance partway through this batch, so the script is incomplete. Lower Pages per request in Settings.
service-used-up-batchs-token =
    { $name } used up this batch's token allowance before writing any of the script. Lower Pages per request in Settings.
service-http = HTTP { $status }. { $http_hint }
service-rejected-api-key-check =
    { $name } rejected the API key. Check the API keys for this service in Settings: { $explanation }
service-does-not-have-model =
    { $name } does not have a model called '{ $model }'. Use the Refresh model list button in Settings to see what your key can use.
service-rejected-request = { $name } rejected the request: { $explanation }
service-request-failed-http =
    { $name } request failed: HTTP { $status }. { $explanation } { $http_hint }
service-could-not-reach-service = Could not reach the service: { $error }
service-service-rejected-api-key = The service rejected the API key. { $http_hint }
service-service-returned-http =
    The service returned HTTP { $status }: { $service_message } { $http_hint }
service-service-returned-unreadable-model = The service returned an unreadable model list.
service-service-returned-no-usable = The service returned no usable models.
service-no-gemini-api-key =
    No Gemini API key is set. Get a free key at aistudio.google.com and enter it in Settings.
service-no-openrouter-api-key =
    No OpenRouter API key is set. Sign up free at openrouter.ai (no credit card needed), create a key, and enter it in Settings.
service-no-api-key-set =
    No API key is set for this service. Enter one in Settings, or switch the AI service.
service-or-put-environment-variable =
    { $missing } Or put it in the environment variable { $variable } and start the app again.
service-no-model-set-service =
    No model is set for this service. Enter one in Settings, or use Refresh model list.
service-service-needs-endpoint-url =
    This service needs an endpoint URL. Enter it in Settings (for example https://api.groq.com/openai/v1).
service-enter-api-key-service =
    Enter the API key for this service first, then refresh the model list.
service-enter-endpoint-url-service =
    Enter the endpoint URL for this service first, then refresh the model list.
service-models =
    { $models ->
        [one] { $models } model
       *[other] { $models } models
    }
service-no-api-keys-saved = No API keys are saved for this service.
service-keys-accepted-does-not =
    { $accepted } of { $results } keys accepted. This does not check how much quota a key has left.
service-hint-overloaded =
    This means the service's servers are temporarily overloaded or having a problem. It is not caused by your key or settings. Wait a few minutes and use Process again to resume; if it keeps happening, try again later or switch to another model or service in Settings.
service-hint-limit =
    This means the service received more requests than your allowance permits. If it is a per-minute limit, increasing the delay between requests in Settings helps; if the daily allowance is used up, it resets later (Gemini's at midnight Pacific time) and Process will resume where it stopped.
service-hint-key =
    This means the service did not accept the API key. Check the key in Settings for missing characters, or create a new key and paste it in.
service-hint-model =
    This usually means the model name does not exist for your key. Use Refresh model list in Settings and pick one from the list.
service-hint-too-large =
    This usually means the request was too large or not accepted. Lowering Pages per request in Settings often fixes it.
service-hint-unreachable =
    This means the service could not be reached at all. Check your internet connection; if it is working, the service may be briefly unreachable, so try again in a few minutes.
service-rate-limit-exceeded = Rate limit exceeded.
service-rate-limit = rate limit: { $explanation }. { $http_hint }
service-blocked-batch-pages-reason =
    { $name } blocked this batch of pages (reason: { $reason }). Try processing again; if it persists, these pages may need a different model.
service-stopped-mid-response-on =
    { $name } stopped mid-response on this batch for safety filtering. Try again, or switch model in Settings.
service-model-not-available-on =
    This model is not available on your API key. Choose another model in Settings.
service-daily-free-quota =
    { $name }'s daily free-tier quota for this model is used up. It resets at midnight Pacific time; your progress is saved, so use Process again after the reset (or switch to a model with a higher daily limit, like a flash-lite model). Google's explanation: { $explanation }
service-note-chatgpt-plus-subscription =
    Note that a ChatGPT Plus subscription does NOT include API usage -- API credit is bought separately at platform.openai.com.
service-content-filter =
    { $name }'s content filter stopped this batch of pages. Try again, or switch model or service in Settings.
service-explanation = { $name }'s explanation: { $explanation }
service-your-account-has-no =
    Your { $name } account has no API credit, so requests can never succeed until it is funded.{ $advice } { $theirs }
service-single-batch-pages-needs =
    A single batch of pages needs more tokens than your { $name } account's per-minute limit allows for model { $model }, so retrying cannot help. Lower Pages per request in Settings (try 1 or 2 -- each page image costs thousands of tokens), or use a model with higher limits. { $theirs }
service-daily-limit =
    { $name }'s daily limit for model { $model } on your account is used up; it resets over the next 24 hours. Your progress is saved -- use Process again later, or switch model or service in Settings. { $theirs }
service-key-error = key { $index }: { $error }
service-all-api-keys-service =
    All { $total } API keys for this service are unavailable. Keys from the same project share one quota; keys from separate projects have their own. Details --
service-label-gemini = Gemini by Google (free tier available)
service-label-openrouter = OpenRouter
service-label-anthropic = Claude by Anthropic
service-label-openai = ChatGPT by OpenAI
service-label-custom = Other OpenAI-compatible service
service-no-key = No { $name } API key is set. Enter one in Settings, or switch the AI service.
