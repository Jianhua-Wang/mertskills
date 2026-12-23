# Google Slides: create once, then edit in place

Google Slides is the default deliverable. A talk has **one** deck and one link
for its whole life. `gslides.json` in the talk folder records it.

- **No `gslides.json` and no link from Boss:** create the deck.
- **Otherwise:** edit that deck. Never create a second one because an edit is
  awkward. If an edit fails, say what failed and stop.

`create` and `images` upload through `gcloud`. If the script says the login has
no Drive access, ask Boss to run `gcloud auth login --enable-gdrive-access` with
the same Google account as the Google Slides connector.

## Create

1. Build and render a temporary `.pptx` for QA (outside the talk folder).
2. `uv run <skill>/scripts/gslides.py create deck.yaml`
3. `uv run <skill>/scripts/gslides.py render ID --out <temp dir>` and look at
   every slide. Conversion can shift line breaks. Chinese is set in Noto Sans SC
   here, because Google has no DengXian.
4. Give Boss the link. Leave no `.pptx` behind unless Boss asked for one.

From here the Google deck is the source of truth, not `deck.yaml`. Boss may
have edited it by hand, so never rebuild it from the YAML.

## Edit

Read the deck first with the Google Slides connector (`read_presentation`),
using a field mask, and pass its `revisionId` as
`writeControl.requiredRevisionId`. Read again before the next batch.

```
revisionId,slides(objectId,slideProperties.notesPage.notesProperties.speakerNotesObjectId,pageElements(objectId,size,transform,shape(placeholder.type,text.textElements.textRun.content),image.contentUrl))
```

| Change | Request (`update_presentation`) |
|---|---|
| Wording | `deleteText` + `insertText` on the shape, or `replaceAllText` limited by `pageObjectIds` |
| New Chinese text | also `updateTextStyle` with `fontFamily: "Noto Sans SC"` on the Chinese characters. Setting the font drops bold, so send `bold: true` with it in headlines and labels (`fields: "fontFamily,bold"`) |
| Speaker notes | `insertText` on the slide's `speakerNotesObjectId` |
| Remove an element or a slide | `deleteObject` |
| Add a slide | `duplicateObject` on a slide with the right layout, then change its text and image |
| Reorder | `updateSlidesPosition` |
| Swap a figure | `replaceImage`, below |

### Swap a figure

The connector accepts an image only as a URL. A temporary private deck supplies
one, so nothing is shared publicly.

1. Redraw the figure at the **same export size** as the old one.
2. `uv run <skill>/scripts/gslides.py images figures/new.png` prints a carrier
   ID. Several images may go in one call, one per slide.
3. Read the carrier with the connector, mask
   `slides.pageElements.image.contentUrl`. The URL expires in about 30 minutes.
4. In the real deck:

   ```json
   {"replaceImage": {"imageObjectId": "<old image>", "url": "<contentUrl>",
                     "imageReplaceMethod": "CENTER_INSIDE"}}
   ```

   The image keeps its ID and its place. With a different aspect ratio it is
   fitted inside the old box and comes out smaller, so then set its size with
   `updatePageElementTransform`. Move or delete any highlight box that no
   longer fits the new figure.
5. `uv run <skill>/scripts/gslides.py cleanup <carrier ID>`

After any edit, render the changed slides (`gslides.py render`, or the
connector's `read_slide_page_thumbnail`) and look at them before reporting.
Report the changes and the same link.
