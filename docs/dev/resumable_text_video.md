# Resuming text-to-video jobs across provider changes

Proposal for [discussion #182](https://github.com/lcy362/agnes-video-generator/discussions/182). No runtime or settings changes in this draft.

A scene submitted through Pixel Router should still poll Pixel Router if the user selects PixelDojo for the next scene. A lost response must not turn a retry into a second purchase. Keep existing Agnes and Infistar tasks on their current paths.

## Boundary

Add an opt-in text-to-video adapter under `core/api/providers/`. Keep `AgnesVideoAPI.submit_video` and `wait_for_video` as the pipeline entry points. Leave references, first/last frames, audio, images and text providers unchanged. Reject unsupported inputs before any billable call.

```python
class TextVideoProvider(Protocol):
    async def submit(self, request: VideoRequest, *, key: str,
                     idempotency_key: str) -> Receipt: ...
    async def poll(self, video_id: str, *, model: str, key: str) -> Observation: ...
```

- A frozen VideoRequest contains the model, prompt, duration, dimensions, optional seed and approved spending limit. Validate the provider's supported combinations and show its cost unit before confirmation.
- Receipt carries the opaque service ID and an optional first observation for synchronous completion.
- Observation carries the same ID, state (pending, completed or failed), optional progress, retry delay, result URL and a sanitized error code. Reject a missing or changed ID. Accept completion only with a usable result.
- Each method makes one request. The caller owns credential selection, domain binding, rate limiting, retry policy, adaptive polling, cancellation, error collection and file validation.

| Selection | Submit | Poll | Result |
| --- | --- | --- | --- |
| Pixel Router | POST /v1/generations with type video and max_cost | GET /v1/generations/{id} | id and output |
| PixelDojo | POST /api/v1/models/p-video/run | GET /api/v1/jobs/{jobId} | jobId and output.video |

Use separate key rings and fixed HTTPS origins (pixelrouter.ai and pixeldojo.ai). Do not repurpose the Agnes domain selector or send Agnes credentials to another service. A custom proxy would require an explicit origin setting and its own credential binding. Defer that option. Fetch signed media without API headers and validate the staged MP4 before replacing a scene file.

## Durable state and recovery

1. Before POST, acquire a per-scene writer lock. Atomically record a versioned request in scene_N/task.json with provider, origin identifier, model, request fingerprint, approval scope, submit-key fingerprint and a fresh idempotency key. Flush this record first. Keep plaintext keys and signed URLs out of state and logs. Use the existing key fingerprint helper.
2. Pass the resolved key only in memory. If the submission outcome is unknown, keep the record. Replay only an identical request with the same key and idempotency token within the provider's guaranteed replay window. When replay safety is unknown, stop for reconciliation. Never rotate accounts or enable rapid submission retries on an ambiguous purchase.
3. Save video_id immediately in the scene record. Then mirror it to SceneTask or SimpleVideoTask and update video_key_hints. Repair a missing mirror from the durable scene record on restart. Stop on conflicting IDs. Treat legacy records containing only video_id as legacy tasks.
4. Resume by stored provider, model and ID. Resolve the existing fingerprint in that provider's ring. Preserve the existing single read-only owner lookup for legacy tasks. For new paid jobs, require the original key if ownership cannot be established. Never submit on a poll error, a key change, a missing file or an expired URL.
5. Keep the shared polling deadline and failure budget. Respect Retry-After without rotating the submitting key. Map transient visibility errors only where documented for that provider. Local cancellation raises VideoTaskCancelled and keeps the receipt. Poll again for a fresh result URL after interrupted downloads. A failed remote job needs explicit approval for a new generation.

## Offline acceptance cases

Record sanitized request and response pairs for each adapter and assert the call sequence.

| Interruption or change | Expected behavior |
| --- | --- |
| Lost POST response | Identical replay when guaranteed safe, otherwise no automatic POST |
| Restart after ID write but before task state update | Restore the mirror and poll once with the original key |
| Changed model, provider or key order | Original provider receives the poll and the new provider receives nothing |
| Removed key, mismatched ID or changed inputs during recovery | Fail closed and keep the receipt |
| Poll 429, local cancel, resume, expired download URL | Respect the delay and recover without another generation |
| Invalid MP4 or interrupted write | Preserve the previous scene file |
| Legacy task, unsupported reference or unapproved charge | Preserve legacy routing and reject unsupported new submissions locally |
