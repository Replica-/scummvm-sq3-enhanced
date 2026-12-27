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

#define FORBIDDEN_SYMBOL_EXCEPTION_getenv

#include "common/scummsys.h"
#include "common/algorithm.h"
#include "common/file.h"
#include "common/list.h"
#include "common/path.h"
#include "graphics/pixelformat.h"
#include "graphics/surface.h"
#include "image/png.h"

#include "sci/sci.h"
#include "sci/resource/resource.h"
#include "sci/graphics/helpers.h"
#include "sci/graphics/palette16.h"
#include "sci/graphics/view.h"
#include "sci/graphics/viewdump.h"

#include <stdlib.h>

namespace Sci {

Common::String viewDumpDirFromEnvironment() {
	const char *dir = getenv("SCI_DUMP_VIEWS");
	return dir ? Common::String(dir) : Common::String();
}

Common::String phraseDumpPathFromEnvironment() {
	const char *p = getenv("SCI_DUMP_PHRASES");
	return p ? Common::String(p) : Common::String();
}

Common::String textDumpPathFromEnvironment() {
	const char *p = getenv("SCI_DUMP_TEXTS");
	return p ? Common::String(p) : Common::String();
}

bool dumpAllPicsFromEnvironment() {
	return getenv("SCI_DUMP_ALL_PICS") != nullptr;
}

static Common::String normaliseDir(const Common::String &dir) {
	Common::String out = dir;
	for (uint i = 0; i < out.size(); i++) {
		if (out[i] == '\\')
			out.setChar('/', i);
	}
	while (out.size() > 1 && out.lastChar() == '/')
		out.deleteLastChar();
	return out;
}

static bool writeText(const Common::String &path, const Common::String &text) {
	Common::DumpFile file;
	if (!file.open(Common::Path(path), true))
		return false;
	file.write(text.c_str(), text.size());
	file.finalize();
	return !file.err();
}

static bool writeCelPng(const Common::String &path, const SciSpan<const byte> &bitmap,
		int16 width, int16 height, byte clearKey, const Palette &pal) {
#ifdef USE_PNG
	const Graphics::PixelFormat format = Graphics::PixelFormat::createFormatRGBA32();
	Graphics::Surface surface;
	surface.create(width, height, format);

	for (int16 y = 0; y < height; y++) {
		for (int16 x = 0; x < width; x++) {
			const byte index = bitmap[y * width + x];
			uint32 color;
			if (index == clearKey)
				color = format.ARGBToColor(0, 0, 0, 0);
			else
				color = format.ARGBToColor(255, pal.colors[index].r, pal.colors[index].g, pal.colors[index].b);
			surface.setPixel(x, y, color);
		}
	}

	bool ok = false;
	Common::DumpFile file;
	if (file.open(Common::Path(path), true)) {
		ok = Image::writePNG(file, surface);
		file.finalize();
		ok = ok && !file.err();
	}
	surface.free();
	return ok;
#else
	return false;
#endif
}

ViewDumpStats dumpAllViews(ResourceManager *resMan, GfxScreen *screen, GfxPalette *palette, const Common::String &outDir) {
	ViewDumpStats stats = { 0, 0, 0 };
	const Common::String base = normaliseDir(outDir);

	Common::List<ResourceId> ids = resMan->listResources(kResourceTypeView);
	Common::sort(ids.begin(), ids.end());

	Common::String index = "{\n  \"views\": [";
	bool firstView = true;

	for (const ResourceId &id : ids) {
		const uint16 viewId = id.getNumber();
		GfxView view(resMan, screen, palette, viewId);

		// Views with their own palette (SCI1+) use it; EGA views use the system
		// palette, which setDefault() filled with the 16 EGA colours.
		const Palette *embedded = view.getPalette();
		const Palette &pal = embedded ? *embedded : palette->_sysPalette;

		const Common::String viewDir = Common::String::format("%s/view_%03d", base.c_str(), viewId);
		Common::String json = Common::String::format("{\n  \"view\": %d,\n  \"embeddedPalette\": %s,\n  \"loops\": [",
				viewId, embedded ? "true" : "false");

		const uint16 loopCount = view.getLoopCount();
		for (uint16 loop = 0; loop < loopCount; loop++) {
			// Mirrored loops come out already mirrored, as getBitmap() returns them.
			json += Common::String::format("%s\n    {\n      \"loop\": %d,\n      \"cels\": [", loop ? "," : "", loop);

			const uint16 celCount = view.getCelCount(loop);
			for (uint16 cel = 0; cel < celCount; cel++) {
				const CelInfo *info = view.getCelInfo(loop, cel);
				const Common::String file = Common::String::format("loop_%02d_cel_%02d.png", loop, cel);
				bool ok = false;
				if (info->width > 0 && info->height > 0) {
					const SciSpan<const byte> &bitmap = view.getBitmap(loop, cel);
					ok = writeCelPng(viewDir + "/" + file, bitmap, info->width, info->height, info->clearKey, pal);
				}
				if (ok)
					stats.cels++;
				else
					stats.failed++;

				// Placement on screen (see GfxView::getCelRect):
				//   left   = x + displaceX - width / 2
				//   bottom = y + displaceY - z + 1
				json += Common::String::format(
					"%s\n        { \"cel\": %d, \"file\": \"%s\", \"width\": %d, \"height\": %d, "
					"\"displaceX\": %d, \"displaceY\": %d, \"clearKey\": %d }",
					cel ? "," : "", cel, ok ? file.c_str() : "", info->width, info->height,
					info->displaceX, info->displaceY, info->clearKey);
			}
			json += "\n      ]\n    }";
		}
		json += "\n  ]\n}\n";

		if (!writeText(viewDir + "/view.json", json))
			stats.failed++;

		index += Common::String::format("%s\n    { \"view\": %d, \"loops\": %d }", firstView ? "" : ",", viewId, loopCount);
		firstView = false;
		stats.views++;
	}

	index += "\n  ]\n}\n";
	writeText(base + "/index.json", index);
	return stats;
}

} // End of namespace Sci
