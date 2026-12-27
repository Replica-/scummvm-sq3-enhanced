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

#ifndef SCI_GRAPHICS_VIEWDUMP_H
#define SCI_GRAPHICS_VIEWDUMP_H

#include "common/str.h"

namespace Sci {

class ResourceManager;
class GfxScreen;
class GfxPalette;

struct ViewDumpStats {
	int views;
	int cels;
	int failed;
};

/**
 * Writes every view resource (SCI0-SCI1.1) to PNG files, one per cel, with
 * the cel's clear key made transparent, plus a view.json per view holding
 * each cel's size and anchor (displaceX/Y) so replacements can line up.
 *
 * Layout: <outDir>/view_NNN/loop_LL_cel_CC.png and <outDir>/view_NNN/view.json
 */
ViewDumpStats dumpAllViews(ResourceManager *resMan, GfxScreen *screen, GfxPalette *palette, const Common::String &outDir);

/**
 * The output folder named by the SCI_DUMP_VIEWS environment variable, or an
 * empty string when it is not set. When set, the engine dumps at start-up
 * and quits without running the game.
 */
Common::String viewDumpDirFromEnvironment();

/** True when SCI_DUMP_ALL_PICS is set: draw every picture once (for the hi-res pic dump) and quit. */
bool dumpAllPicsFromEnvironment();

/** SCI_DUMP_PHRASES: where to write every script's parser sentences (empty when not set). */
Common::String phraseDumpPathFromEnvironment();
Common::String textDumpPathFromEnvironment();

} // End of namespace Sci

#endif // SCI_GRAPHICS_VIEWDUMP_H
