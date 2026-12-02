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
	enum { kScale = 4, kMaxSpill = 2 };

	struct Replacement {
		uint16 width, height;  // in 4x pixels
		Common::Array<byte> rgba;
	};

	struct Record {
		Common::Rect rect;     // cel rect on the 320x200 screen (unclipped)
		byte priority;
		const Replacement *art;
		uint16 tintKey = 0xFFFF; // a character with lighting variants: its base view (see views.txt)
	};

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
	uint16 beginCel(uint16 viewId, int16 loopNo, int16 celNo, const Common::Rect &screenRect, byte priority);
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
	void forgetPicture() { _picArt = nullptr; }

	/** 4x RGBA of the room background at screen pixel (x, y), or nullptr. */
	const byte *pictureBlock(int16 x, int16 y, byte shownColor) const {
		if (!_picArt || !_picRect.contains(x, y) || _picVisual[y * _width + x] != shownColor)
			return nullptr;
		return &_picArt->rgba[((y * kScale) * _picArt->width + x * kScale) * 4];
	}
	uint16 pictureArtWidth() const { return _picArt ? _picArt->width : 0; }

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
	const Replacement *findReplacement(uint16 viewId, int16 loopNo, int16 celNo);
	Replacement *loadPng(const Common::String &path);
	void loadViewTints();

	// Lighting variants (views.txt): a variant view is drawn as its base view's art, recoloured.
	Common::HashMap<uint16, uint16> _variantBase;  // variant view -> base view
	Common::HashMap<uint16, Tint> _variantTint;    // variant view -> its colouring
	Common::HashMap<uint32, bool> _variantSkip;    // variant frames (view << 16 | loop << 8 | cel) with their own art
	struct TintState {
		Tint now, target;
		uint32 last = 0;
		Common::Rect rect; // where the character was last drawn
	};
	Common::HashMap<uint16, TintState> _tintState; // per base view

	const Replacement *_picArt;
	Common::Array<byte> _picVisual; // the screen right after the picture was drawn
	Common::Rect _picRect;
	Common::HashMap<uint16, Replacement *> _picCache;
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
	Common::HashMap<uint32, Replacement *> _cache; // nullptr = no replacement on disk
	Common::Array<Replacement *> _owned;

public:
	~HiResSprites();
};

extern HiResSprites *g_hiresSprites;

/** The 1280x800 full-colour driver that composites replacements. */
GfxDriver *createHiResSpriteDriver(HiResSprites *sprites, uint16 width, uint16 height);

} // End of namespace Sci

#endif // SCI_GRAPHICS_HIRES_H
