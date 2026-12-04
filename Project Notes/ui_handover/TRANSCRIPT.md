# Narration transcript - UI walkthrough, 4 December 2026

**Source:** `ui_handover/narration.mp3` in the supplied handover folder (7:51).  
**Method:** The requested `whisper narration.mp3 --model medium --language en --task transcribe --output_format all` command failed because `whisper` was not on PATH. The installed Python module then failed to decode MP3 because `ffmpeg` was unavailable. This timestamped fallback was produced by the locally installed Vosk small English model. It is imperfect automatic recognition, not a human-verified verbatim transcript. Unreliable phrases are marked `[unclear]`; implementation requirements are taken only from clear speech and user clarifications.

## Timestamped recognition

- **00:00-00:13** - "This is not the [unclear] map that we want to show initially. It has to be the [unclear] ... from Barcelona, open it up."
- **00:15-00:40** - "The first view should be from Barcelona, like this one. [unclear] ... the buildings have to be [unclear] ... [unclear] has to be changed."
- **00:41-00:58** - After selecting a building: "[unclear] layout ... [unclear] panels have to be placed properly on the building ..."
- **01:03-01:17** - "[unclear] not working well ... select another [unclear] map that has building shapes and is easy to have representation."
- **01:21-01:55** - "Here is too much text again ... [unclear] options ... give graphics to understand ... calculation ... Reduce the text hugely; make one of this in a graph so it's easy ... by the user. This could also be explained as a graphic."
- **02:07-02:26** - "Another investment diagram should be shown on the map so it keeps the users hooked ... [unclear] the legal fee option ... Investment options should also be shown in a graphic ..."
- **02:30-03:19** - "Going to the research view ... graphs in each area ... [unclear] all the other building options ... [unclear] the existing options of the buildings that we selected ..."
- **04:30-04:48** - "This kind of graphic has to be shown in the 3D map when the sharing page is opened ... this is one building, and within 100 meters [it] can share with these buildings ... at 500 meters ... that has to be clearly shown."
- **05:06-05:39** - "[unclear] instead of having a separate research view, add another key ... view here on the site ... for each building ... research is being shown individually in detail along with all of these three ... [unclear] ..."
- **05:44-06:02** - "Also note that the [unclear] in the map ... [unclear] ... try fixing that ... use a different [unclear] model."
- **06:03-06:23** - "Ask any questions that you think might ... [unclear] ... better thing here ... the building is missing ..."
- **06:14-06:35** - "Try using a [unclear] ... OpenStreetMap is a good one, but it has a lot of text ... roads are labelled and hospitals are labelled ... try basing it off something that is needed and does not have too much information bombarded into this area."
- **06:43-07:31** - "Make sure the graphics of sharing ... [show] the host building in one colour and the other buildings in different colours ... preferably a dark orange ... sharing auction [buildings] a lighter shade of orange ... while research is happening [show] a circle of 400 meter radius as an area ..."
- **07:45-07:51** - "I will keep learning small changes ... continue working on this list."

## Clear requests confirmed by the user

- Make Research a fourth tab within each building view.
- Show both 100 m and 500 m neighbour search radii. This resolves the later unclear 400 m mention.

## Confidence note

Map styling, directional sharing links, participant graphics, an investment visual, and reducing explanatory text are clear at the intent level. Exact wording in several sentences is not recoverable from the fallback transcript. The implementation therefore uses existing data and neutral labels rather than inventing narrated copy.
