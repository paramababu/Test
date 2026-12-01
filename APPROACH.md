# Approach (brief explanation)

**Approach and why.** A good children's class shows up in *what is said*, *how it sounds*
and *what is on screen*, so the app gathers evidence from all three before judging.
Speech is transcribed locally with faster-whisper. Each segment is tagged as teacher or
student using voice pitch: the teacher is the dominant voice, and children's voices are
higher. From that it measures student talk share, questions, turn-taking and monologue
length. Signal analysis finds dead air, noise and clipping. OpenCV samples frames to
measure whether the camera is on, whether slides or a whiteboard are used, and frozen or
black screens. Claude then judges the class against a written rubric, using the
transcript, the metrics and 8 face-blurred key frames. Engagement and teaching come first;
technical problems count in proportion to the learning they cost. Structured output forces
specific, timestamped evidence and a note on which signals were discounted. A rule-based
scorer gives a baseline and a no-key fallback.

**What worked / failed.** On synthetic test classes, the pitch-based speaker split
correctly separated teacher lines from student answers, and the pipeline runs a short clip
in under 20 s on CPU. The Claude request was checked against a stub server but not run
live, and the shared sample recordings could not be read when this was built (the folders
appeared empty), so the calibration step (`classq.calibrate`) is ready but has not been
run on them yet.

**Limitations.** Pitch-based speaker tags are approximate (e.g. a high-voiced teacher, or
several children talking at once). Whisper `base` mis-hears some accented or noisy speech. The calibration set is small, so reference profiles are only indicative.
Long classes take several minutes to transcribe on a free CPU. Frame analysis uses simple
heuristics (Haar face detection, edge density), not real understanding of the scene.
