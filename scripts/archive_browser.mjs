// The Offline Archive Tests job mounts the generated site at /site.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import puppeteer from 'puppeteer';

const reports = new Map([
    ['/data/2007/TFpaIAAFWorlds.html', 0],
    ['/data/2007/YXCPAChamps07.html', 0],
    ['/data/2007/nikecharity.html', 0],
    ['/data/test-pausatf.html', 0],
    ['/data/test5.html', 0],
    ['/test.html', 0],
    ['/data/ytfagegroups.html', 0],
    ['/data/ytfagegroups2011.html', 0],
    ['/data/2007/ybckchks.html', 1],
    ['/data/2007/ybckchks62007.html', 1],
    ['/data/2008/ybckchks.html', 1],
    ['/data/2008/ybckchksbyclub.html', 1],
    ['/data/ybckchks.html', 1],
    ['/data/ybckchksa.html', 1],
    ['/data/ybckchksteam.html', 1],
    ['/data/ybckchksteama.html', 1],
    ['/ybckchks.html', 1],
    ['/data/2000/XCCHAMPS00ag.html', 7],
    ['/data/2000/XCCRY00ag.html', 7],
    ['/data/2000/XCChampsTeam.html', 7],
    ['/data/2000/XCSHORE00ag.html', 7],
    ['/data/2000/XCTAM00ag.html', 8],
    ['/data/2000/XCGGP00.html', 1],
    ['/data/2000/XCGGPW00.html', 1],
    ['/data/2000/XCGGP00ag.html', 7],
    ['/data/2000/XCEMP00ag.html', 7],
    ['/data/2000/XCHOY00ag.html', 6],
    ['/data/2000/XCChamps00.html', 1],
    ['/data/2000/XCChampsMasters00.html', 1],
    ['/data/2000/XCChampsWomen00.html', 1],
    ['/data/2000/XCChampsMen00.html', 1],
    ['/data/2001/XCEMP01.html', 3],
    ['/data/2002/XCSC2002.html', 3],
    ['/data/2003/XCEMP2003.html', 3],
    ['/data/2003/XCTAM2003.html', 3],
    ['/data/2004/2005/XCFLS2005.html', 3],
    ['/data/2005/XCFLS2005.html', 3],
    ['/data/2006/XCPRE2006.html', 3],
    ['/data/2006/XCSCRUZ2006.html', 2],
    ['/data/2008/XCTAM2008.html', 3],
    ['/data/2008/XCTAM2008a.html', 3],
    ['/indexyouth.alex.html', 0],
    ['/data/indexpafoundation.html', 0],
    ['/data/pafound.about.html', 0],
    ['/data/pafound.archives.html', 0],
    ['/data/pafound.contacts.html', 1],
    ['/data/pafound.directorsinfo.html', 1],
    ['/data/pafound.meetings.html', 0],
    ['/data/pafound.mission.html', 0],
    ['/data/pafoundtestimonials.html', 0],
    ['/data/2004/RWStandings2004.html', 4],
    ['/data/2004/RW2004Rules.html', 1],
    ['/data/2005/RW2005Rules.html', 1],
    ['/data/2004/2005/RW2005Rules.html', 1],
    ['/data/rwrules.html', 0],
    ['/RRIndividualPayouts2013.html', 1],
    ['/data/2004/2005/XCTeamPayouts2005.html', 1],
    ['/data/2005/XCTeamPayouts2005.html', 1],
    ['/data/2007/RRTeamPayouts2007.html', 1],
    ['/data/2008/RRTeamPayouts2007.html', 0],
    ['/data/XCTeamPayouts2010.html', 1],
    ['/data/yrules09.html', 0],
    ['/data/youthop4.1.09.html', 0],
    ['/data/2008/ytfPAC2008info.html', 4],
    ['/data/2007/indexyouth.html', 0],
    ['/data/2007indexyouth.html', 0],
    ['/data/XC.html', 0],
    ['/data/2001/XCResults.html', 0],
    ['/data/2003/XCYear-endMoney2003.html', 2],
    ['/data/1996/MarMen.html', 1],
    ['/data/1997/10KA97.html', 1],
    ['/data/1997/13M97.html', 1],
    ['/data/1997/26M97.html', 1],
    ['/data/1997/XCNat97.html', 1],
    ['/data/1998/12K98ag.html', 2],
    ['/data/2005/RWteamresults2005.html', 6],
    ['/data/2005/RWteamresults2005b.html', 3],
    ['/data/2004/2005/RWteamresults2005.html', 6],
    ['/data/2004/2005/RWteamresults2005b.html', 3],
    ['/data/2006/RWteamresults2006.html', 6],
    ['/data/2006/RRMile2006.html', 8],
    ['/data/2007/RRMile2007.html', 28],
    ['/data/2004/RR8Ks2004.html', 1],
    ['/data/2005/RR8Ks2005.html', 1],
    ['/data/2006/RR8Kps2006.html', 2],
    ['/data/2006/RR8Ks2006.html', 1],
    ['/data/2007/RR8Ks2007.html', 2],
    ['/data/2008/RR8KS2008.html', 1],
    ['/data/2011/xcschedule2011.html', 1],
    ['/data/2011/offldr.html', 2],
    ['/data/2011/pardoftheyear.html', 0],
]);

const youthBulletin = '/indexyouth.5.18.2011.html';

const banners = new Map([
    ['/data/2001/LDRMinutes20010107.html', '/data/banners/HeaderLDR.gif'],
    ['/data/LDRTravelMenu.html', '/data/banners/HeaderLDRTravel.gif'],
    ['/data/2004/MTFResults2004.html', '/data/banners/HeaderMTF.gif'],
    ['/data/2003/RWMinutes2003-10-25.html', '/data/banners/HeaderRW.gif'],
    ['/data/2002/TFResults2002.html', '/data/banners/HeaderTF.gif'],
    ['/data/2000/TFResults.html', '/data/banners/HeaderTrack.gif'],
    ['/data/1998/UMResults98.html', '/data/banners/HeaderUM.gif'],
    ['/data/2002/YTFResults2002.html', '/data/banners/HeaderY.gif'],
    ['/data/2005/RRMile2005b.html', '/data/2007/HeaderRR.gif'],
]);

const homepages = [
    '/index.html', '/index-11-20-14.html', '/index-11-6-14.html',
    '/index033009.html', '/index1.10.10.html', '/index1.30.12.html', '/index1.30b.html',
    '/index8-20.html', '/index8-23-09.html', '/indexb.html',
    '/indexpa11.16.10.html', '/indexpa11.24.10a.html',
];

async function checkHomepage(page, path, width) {
    await page.goto('https://archive.test' + path);
    const links = await page.$$('nav#topbar[aria-label="Association"] > a');
    const expected = ['membership', 'faq', 'aboutpausatf', 'news', 'pacontacts'];
    if (path === '/index.html' || path.startsWith('/index-11-')) expected.push('indexpafoundation');
    assert.equal(links.length, expected.length, path);
    for (const [index, link] of links.entries()) {
        await page.keyboard.press('Tab');
        assert.equal(await link.evaluate(anchor => new URL(anchor.href).pathname),
            '/data/' + expected[index] + '.html', path);
        assert.ok(await link.evaluate(anchor =>
            anchor === document.activeElement && anchor.matches(':focus-visible') &&
            getComputedStyle(anchor).outlineStyle !== 'none' && anchor.textContent.trim().length > 0
        ), path + ' keyboard access to ' + expected[index]);
    }
    const sidebarLinks = await page.$$eval('#sidebar li a', items => items.map(item => item.pathname));
    for (const destination of ['/indexyouth.html', '/indexxc.html', '/indexofficials.html', '/indexcalendar.html']) {
        assert.ok(sidebarLinks.includes(destination), path + ' sidebar missing ' + destination);
    }
    const layout = await page.evaluate(() => {
        const box = selector => document.querySelector(selector).getBoundingClientRect();
        const sidebar = box('#sidebar');
        const content = box('#content');
        const first = box('.home-columns > div:first-child');
        const second = box('.home-columns > div:nth-child(2)');
        return {
            overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
            stacked: sidebar.top >= content.bottom && second.top >= first.bottom,
            adjacent: sidebar.left >= content.right && second.left >= first.right,
        };
    });
    assert.equal(layout.overflow, 0, path + ' overflow at ' + width);
    assert.ok(width === 320 ? layout.stacked : layout.adjacent, path + ' columns at ' + width);
}

async function serveArchive(page) {
    const assets = new Map([
        ['/data/foundation/pafoundationlogo.png', 'image/png'],
        ['/data/foundation/pafoundcollage.jpg', 'image/jpeg'],
        ['/data/foundation/patestimonialsweb.jpg', 'image/jpeg'],
        ['/legacy-archive.css', 'text/css'],
        ['/data/banners/PAbanner2007.jpg', 'image/jpeg'],
        ['/data/archive-tabs.js', 'text/javascript'],
        ['/data/archive-bar.js', 'text/javascript'],
        ['/index2009b.css', 'text/css'],
        ['/data/2008/Logopage2.jpg', 'image/jpeg'],
        ['/data/2003/HeaderXC.gif', 'image/gif'],
        ['/data/2003/teamusa.jpg', 'image/jpeg'],
        ['/data/2008/USATFvert.gif', 'image/gif'],
    ]);
    for (const photo of [
        'Kosinski', 'Richardson', 'tn_billyMills', 'tn_diazConnell', 'youngbloodgwi',
        'ytfbrianastewart', 'ytfntljos07racewalk', 'ytfsorensen07th', 'ytfyoungbloodsm',
        'youthbannerC', 'valentine7actionb', 'simplot_purvis', 'simplot_catc', 'simplot_hardiman',
    ]) assets.set('/data/youth/' + photo + '.jpg', 'image/jpeg');
    for (const asset of banners.values()) assets.set(asset, 'image/gif');
    const files = new Map();
    for (const path of [youthBulletin, '/data/umrules.html', '/data/coachlist06.html', ...homepages, ...reports.keys(), ...banners.keys(), ...assets.keys()]) {
        files.set('https://archive.test' + path, {
            contentType: assets.get(path) ?? 'text/html',
            body: await readFile('/site' + path),
        });
    }
    await page.setRequestInterception(true);
    page.on('request', request => {
        const file = files.get(request.url());
        return file ? request.respond(file) : request.abort();
    });
}

async function checkPhotoTabs(page) {
    await page.focus('#tabOneLabel');
    for (const [key, id] of [
        ['ArrowLeft', 'tabthree'], ['ArrowRight', 'tabone'], ['End', 'tabthree'], ['Home', 'tabone'],
    ]) {
        await page.keyboard.press(key);
        assert.equal(await page.$eval('[role="tab"]:focus', tab => tab.getAttribute('aria-controls')), id);
        assert.equal(await page.$eval('[role="tabpanel"]:not([hidden])', panel => panel.id), id);
    }
    await page.hover('#tabTwoLabel');
    assert.ok(await page.$$eval('#tabtwo img', photos =>
        photos.length === 2 && photos.every(photo => photo.loading === 'eager')));
    await page.click('#tabTwoLabel');
    assert.equal(await page.$eval('[aria-selected="true"]', tab => tab.id), 'tabTwoLabel');
    assert.equal(await page.$$eval('[role="tabpanel"]:not([hidden]) img', photos => photos.length), 2);
}

async function checkSearchBar(page, width) {
    await page.goto('https://archive.test/data/1997/10KA97.html');
    const search = async query => {
        await page.$eval('.archive-bar input', (input, value) => { input.value = value; input.focus(); }, query);
        await page.keyboard.press('Enter');
        return page.evaluate(() => ({
            status: document.querySelector('.archive-bar [role="status"]').textContent,
            inResults: Boolean(getSelection().anchorNode?.parentElement.closest('.race-scroll')),
        }));
    };
    assert.deepEqual(await search('Nobody With This Name'), { status: 'Not found', inResults: false });
    assert.deepEqual(await search('Berkeley'), { status: '', inResults: true });
    assert.equal(await page.$eval('.archive-bar a', link => link.pathname), '/data/');
    assert.ok(await page.$eval('.archive-bar', bar => bar.getBoundingClientRect().right <= window.innerWidth));
    console.log(width, 'search bar passed');
}

async function checkKeyboard(page, path, regions) {
    const count = regions.length;
    // Some reports have an appeals link before the first group of results.
    const links = await page.$$eval('a[href], input', controls => controls.length);
    let reached = 0;
    for (let tab = 0; tab < count + links && reached < count; tab++) {
        await page.keyboard.press('Tab');
        const region = regions[reached];
        if (!await region.evaluate(element => document.activeElement === element)) continue;

        const label = await region.evaluate(element => {
            const heading = document.getElementById(element.getAttribute('aria-labelledby'));
            return heading?.textContent.trim();
        });
        assert.ok(label, path + ' missing region label');
        assert.ok(await region.evaluate(element =>
            element.matches(':focus-visible') && getComputedStyle(element).outlineStyle !== 'none'
        ), path + ' missing focus indicator for ' + label);
        assert.ok(await region.evaluate(element => element.scrollWidth > element.clientWidth),
            path + ' expected wide results for ' + label);
        const start = await region.evaluate(element => element.scrollLeft);
        await page.keyboard.press('ArrowRight');
        await page.waitForFunction((element, left) => element.scrollLeft > left, { timeout: 3000 }, region, start);
        reached++;
    }
    assert.equal(reached, count, path + ' keyboard traversal');
}

const browser = await puppeteer.launch({ args: ['--no-sandbox'] });
try {
    const page = await browser.newPage();
    await serveArchive(page);
    await page.goto('https://archive.test' + youthBulletin);
    for (const [headline, file] of [
        ['3M Invitational Results', '3m_results.html'],
        ['3M Invitational Meet Preview', '3mtc.html'],
    ]) {
        const selector = `::-p-aria([name="Read more » — ${headline}"][role="link"])`;
        assert.equal(await page.$eval(selector, link => link.pathname), '/data/2011/youth/' + file);
    }
    console.log('Youth bulletin links have distinct accessible names');
    for (const width of [320, 1200]) {
        await page.setViewport({ width, height: 800 });
        for (const path of homepages) await checkHomepage(page, path, width);
        console.log(width, homepages.length, 'association homepages passed');
        for (const [path, asset] of banners) {
            await page.goto('https://archive.test' + path);
            assert.ok(await page.$eval(`img[src="${asset}"]`, image =>
                image.naturalWidth > 0 && image.width > 0 && image.width <= window.innerWidth &&
                image.alt.trim().length > 0), path + ' missing, oversized or unlabeled banner');
        }
        console.log(width, banners.size, 'sport banners passed');
        for (const [path, count] of reports) {
            await page.goto('https://archive.test' + path);
            if (path === '/data/test5.html') await checkPhotoTabs(page);
            if (path === '/test.html') {
                await page.focus('summary');
                for (const open of [false, true]) {
                    await page.keyboard.press('Enter');
                    assert.equal(await page.$eval('#left', details => details.open), open);
                }
            }
            await page.$$eval('img', images => Promise.all(images.map(image => {
                image.loading = 'eager';
                return image.decode();
            })));
            if (path === '/data/2007/indexyouth.html') {
                await page.focus('#tfActuator');
                await page.keyboard.press('Enter');
                await page.keyboard.press('Tab');
                assert.equal(await page.evaluate(() => document.activeElement.getAttribute('href')),
                    '/data/2007/ytfschedule2007.html', 'Track and field menu keyboard access');
            }
            if (await page.$('.youth-schedules')) {
                const tables = await page.$$('.youth-schedules table');
                assert.equal(tables.length, 6, path);
                for (const table of tables) {
                    assert.ok(await table.evaluate(element =>
                        element.getBoundingClientRect().right <= window.innerWidth), path + ' schedule overflow');
                }
            }
            const regions = await page.$$('.race-scroll');
            assert.equal(regions.length, count, path);
            const overflow = await page.evaluate(() =>
                document.documentElement.scrollWidth - document.documentElement.clientWidth);
            assert.equal(overflow, 0, path + ' page overflow at ' + width);
            if (width === 320) await checkKeyboard(page, path, regions);
            console.log(width, path, 'passed');
        }
        await checkSearchBar(page, width);
        await page.goto('https://archive.test/data/umrules.html');
        const ruleTables = await page.$$eval('table', tables => tables.map(table => ({
            headers: [...table.querySelectorAll('th[scope="col"]')].map(header => header.textContent.trim()),
            rows: table.rows.length,
        })).filter(table => table.headers.includes('Division') || table.headers.includes('Minimum distance')));
        assert.deepEqual(ruleTables, [
            { headers: ['Division', 'Age range'], rows: 7 },
            { headers: ['Duration', 'Minimum distance'], rows: 5 },
            { headers: ['Duration', 'Minimum distance'], rows: 5 },
        ]);
        const teamDivisions = await page.$$eval('#team-divisions > li', items => items.map(item => item.textContent.trim()));
        assert.deepEqual(teamDivisions, ['MEN', 'WOMEN', 'MIXED']);
        assert.ok(await page.$eval('#team-divisions', list => list.getBoundingClientRect().right <= window.innerWidth));
        await page.goto('https://archive.test/data/coachlist06.html');
        const coachTables = await page.$$eval('table[role="presentation"]', tables => tables.length);
        assert.equal(coachTables, 3);
        const coachHeaders = await page.$$eval('th[scope="col"]', headers => headers.map(header => header.textContent.trim()));
        assert.deepEqual(coachHeaders, [
            'name', 'school or club', 'e-mail address',
            'name', 'school or club', 'e-mail address',
            'name', 'school or club', 'e-mail address',
            'name', 'school or club', 'e-mail address',
        ]);
        console.log(width, 'ultra rules table headers passed');
    }
} finally {
    await browser.close();
}
