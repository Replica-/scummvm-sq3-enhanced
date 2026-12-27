/* ScummVM - Graphic Adventure Engine
 *
 * ScummVM is the legal property of its developers, whose names
 * are too numerous to list here. Please refer to the COPYRIGHT
 * file distributed with this source distribution.
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 *
 */

#ifndef SCI_GRAPHICS_HIRES_H
#define SCI_GRAPHICS_HIRES_H

#include "common/array.h"
#include "common/hashmap.h"
#include "common/rect.h"
#include "common/str.h"

namespace Sci {

class GfxDriver;
class GfxScreen;

/**
 * High-resolution sprite replacement for 320x200 SCI0-SCI1.1 games.
 *
 * The game keeps drawing into its 320x200 screens exactly as before. When a
 * view cel that has a replacement picture is drawn, every screen pixel it
 * writes is "claimed": we remember which cel drew it and the colour that was
 * underneath. The 4x full-colour driver then builds each frame from the
 * screen with claimed pixels replaced by what was under them, and paints the
 * replacement pictures on top at 4x, tested pixel by pixel against the
 * game's priority screen so things in front still hide the sprite.
 *
 * Replacements: <dir>/view_NNN/loop_LL_cel_CC.png, RGBA, normally 4x the
 * cel's size; a picture larger than that is centred on the cel (so it may
 * spill past the original outline by a few pixels).
 *
 * Enabled by the SCI_HIRES_DIR environment variable.
 */
class HiResSprites {
public:
	enum { kScale = 4, kMaxSpill = 2, kWindowShadow = 3 }; // kWindowShadow: low-res pixels of a box's drop shadow
	// The screen itself has this many pixels per composed 4x pixel (2560x1600): sprites, text and the verb bar
	// are doubled, the room's background shows in full detail. Mouse positions from the backend are in these.
	enum { kOut = 2 };

	struct Replacement {
		uint16 width, height;  // in 4x pixels
		Common::Array<byte> rgba;
		const Replacement *fine = nullptr; // the same cel at the screen's resolution (kOut x this one): loop_LL_cel_CC_2x.png
	};

	struct Record {
		Common::Rect rect;     // cel rect on the 320x200 screen (unclipped)
		Common::Rect limit;    // the edges of its port that cut the cel (the art stops there too)
		byte priority;
		mutable const Replacement *art; // in the art set artSet; artFor() keeps it in step with the current one
		mutable byte artSet = 0;
		uint32 artKey = 0;     // the art's view << 16 | loop << 8 | cel
		uint16 tintKey = 0xFFFF; // a character with lighting variants: its base view (see views.txt)
		bool groundShadow = false; // a walking character: a soft shadow on the ground at its feet
	};

	/**
	 * The art shown: the game's own pixels, the painted set (<dir>), or the pixel art set (<dir>/klein,
	 * with <dir> for whatever it doesn't have). F11 goes round them; the choice is kept in the
	 * configuration (hires_art). SCI_HIRES_ART=0/1/2 picks one for a test run, without keeping it.
	 */
	enum ArtSet { kArtOriginal = 0, kArtPainted = 1, kArtKlein = 2, kArtSets = 3 };
	bool originalArt() const { return _artSet == kArtOriginal; }
	bool kleinArt() const { return _artSet == kArtKlein; }
	Common::String kleinDir() const { return _dir + "/klein"; }
	void nextArtSet();
	const Replacement *artFor(const Record &rec);

	/** Set by GfxAnimate while it draws a cast member that can walk (an Actor): its cels cast a shadow. */
	bool drawingActor = false;

	/** rgb' = m rgb + offset, colours 0..1, rows r, g, b: m[row * 4 + col], offset in m[row * 4 + 3]. */
	struct Tint {
		float m[12];
		static Tint identity() {
			Tint t;
			for (int i = 0; i < 12; i++)
				t.m[i] = (i % 5 == 0) ? 1.0f : 0.0f;
			return t;
		}
		bool isIdentity() const {
			const Tint id = identity();
			for (int i = 0; i < 12; i++)
				if (ABS(m[i] - id.m[i]) > 0.002f)
					return false;
			return true;
		}
	};

	/**
	 * The colouring for a record of a character with lighting variants, faded towards the
	 * variant the game shows now (so Roger darkens smoothly in shadow instead of switching
	 * sprites); nullptr when none applies.
	 */
	const Tint *tintFor(const Record &rec);
	/** While a lighting fade is under way: the screen rect to redraw. */
	bool tintFading(Common::Rect &rect);

	/** Returns a new instance when SCI_HIRES_DIR is set, otherwise nullptr. */
	static HiResSprites *createFromEnvironment();

	explicit HiResSprites(const Common::String &dir);

	/** The replacement art folder (SCI_HIRES_DIR). */
	const Common::String &dir() const { return _dir; }

	void attach(GfxScreen *screen, uint16 width, uint16 height);

	/** Starts drawing a cel; returns a record id, or 0 when the cel has no replacement. */
	uint16 beginCel(uint16 viewId, int16 loopNo, int16 celNo, const Common::Rect &screenRect, byte priority,
	                const Common::Rect &limit);
	/** Call just before the cel writes newColor at (x, y). */
	void claim(int16 x, int16 y, uint16 recordId, byte newColor);

	/** Forget every claim (new room picture, restored game). */
	void clearAll();

	/**
	 * A room picture has just been drawn. For a full (not add-to) picture
	 * this snapshots the screen: wherever the screen still shows that
	 * snapshot, the composer draws <dir>/pic_NNN.png (4x the screen) instead.
	 * picRect is the picture port on screen (below the status line).
	 */
	void pictureDrawn(uint16 picId, bool addToFlag, const Common::Rect &picRect);
	void forgetPicture() { _picArt = nullptr; _picShown = false; }
	/** Counts full room pictures drawn (test logs: when a room appeared); pictureId() is the last one. */
	uint32 pictureSerial() const { return _picSerial; }
	uint16 pictureId() const { return _picId; }

	/** 4x RGBA of the room background at screen pixel (x, y), or nullptr. */
	const byte *pictureBlock(int16 x, int16 y, byte shownColor) const {
		if (!_picArt || originalArt() || !_picRect.contains(x, y) || _picVisual[y * _width + x] != shownColor)
			return nullptr;
		return &_picArt->rgba[((y * kScale) * _picArt->width + x * kScale) * 4];
	}
	uint16 pictureArtWidth() const { return _picArt ? _picArt->width : 0; }
	/**
	 * The background at the screen's own resolution (kOut x the 4x picture), RGBA: pic_NNN_2x.png beside
	 * pic_NNN.png, or the 4x picture enlarged smoothly. Only the current room's is kept. detailSerial()
	 * changes when it does.
	 */
	const Common::Array<byte> &pictureDetail();
	uint32 detailSerial() const { return _detailSerial; }

	// Kept in step with GfxScreen::bitsSave / bitsRestore for the visual screen.
	int bitsDataSize(const Common::Rect &rect) const { return rect.width() * rect.height() * 4; }
	void bitsSave(const Common::Rect &rect, byte *&memoryPtr) const;
	void bitsRestore(const Common::Rect &rect, const byte *&memoryPtr);

	bool isOwned(int16 x, int16 y, byte shownColor) const {
		const uint idx = y * _width + x;
		return _owner[idx] != 0 && _ownColor[idx] == shownColor;
	}
	uint16 ownerAt(int16 x, int16 y) const { return _owner[y * _width + x]; }
	byte underAt(int16 x, int16 y) const { return _under[y * _width + x]; }
	const Record &record(uint16 id) const { return _records[id - 1]; }
	GfxScreen *screen() const { return _screen; }
	bool logDraws() const { return _logDraws; }
	uint16 width() const { return _width; }
	uint16 height() const { return _height; }

private:
	const Replacement *findReplacement(uint32 key, byte artSet);
	const Replacement *findPicture(uint16 picId, byte artSet);
	/** The set new cels and pictures load from (the painted one while the original is shown). */
	byte loadSet() const { return _artSet == kArtKlein ? kArtKlein : kArtPainted; }
	byte _artSet = kArtPainted;
	bool _artSetFixed = false; // by SCI_HIRES_ART
	bool _picShown = false;    // a full picture is on screen, whether or not it has art
	Replacement *loadPng(const Common::String &path);
	/** A room painting just loaded: soft depth on its large flat areas (see hires.cpp). */
	static void shadeFlatAreas(Replacement *art, uint16 picId);
	void loadViewTints();

	// Lighting variants (views.txt): a variant view is drawn as its base view's art, recoloured.
	Common::HashMap<uint16, uint16> _variantBase;  // variant view -> base view
	Common::HashMap<uint16, Tint> _variantTint;    // variant view -> its colouring
	Common::HashMap<uint16, Tint> _variantTintKlein; ///< klein/views.txt: its own light for the same variants
	Common::HashMap<uint32, bool> _variantSkip;    // variant frames (view << 16 | loop << 8 | cel) with their own art
	struct TintState {
		Tint now, target;
		uint32 last = 0;
		Common::Rect rect; // where the character was last drawn
	};
	Common::HashMap<uint16, TintState> _tintState; // per base view

	const Replacement *_picArt;
	const Replacement *_detailOf = nullptr; // the picture _detail was made from
	Common::Array<byte> _detail;
	uint32 _detailSerial = 0;
	uint32 _picSerial = 0;
	uint16 _picId = 0;
	Common::Array<byte> _picVisual; // the screen right after the picture was drawn
	Common::Rect _picRect;
	Common::HashMap<uint16, const Replacement *> _picCache[kArtSets];
	Common::String _dumpPicsDir;     // SCI_HIRES_DUMP_PICS: write each drawn picture as pic_NNN.png
	bool _logDraws;                  // SCI_HIRES_LOG: list every picture and cel drawn (debug level 1)
	Common::HashMap<uint32, bool> _loggedCels;

	Common::String _dir;
	GfxScreen *_screen;
	uint16 _width, _height;
	Common::Array<uint16> _owner;  // record id per pixel, 0 = not a replaced sprite
	Common::Array<byte> _under;    // colour under the sprite pixel
	Common::Array<byte> _ownColor; // colour the sprite wrote (if the screen differs, someone drew over it)
	Common::Array<Record> _records;
	Common::HashMap<uint32, const Replacement *> _cache[kArtSets]; // nullptr = no replacement on disk
	Common::Array<Replacement *> _owned;

public:
	~HiResSprites();
};

extern HiResSprites *g_hiresSprites;

/** The full-colour driver that composites replacements at 1280x800 and shows them at 2560x1600. */
GfxDriver *createHiResSpriteDriver(HiResSprites *sprites, uint16 width, uint16 height);

/**
 * Box text in a clear font: GfxText16::Box hands over each text box it drew (its rect on screen, the
 * whole text, alignment -1 right / 0 left / 1 centre, pen colour). The driver lays the text out again
 * across the box in <dir>/ui/text.ttf at 4x, word-wrapped, the biggest size that fits, for as long as
 * the screen still shows exactly the pixels the game drew there.
 */
void hiResTextBlock(const Common::Rect &rect, const Common::String &text, int align, byte penColor, int16 lineHeight);

} // End of namespace Sci

#endif // SCI_GRAPHICS_HIRES_H
