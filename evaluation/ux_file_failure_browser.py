"""Regression: optional coarse CSV read error cannot become omitted after edits."""
import argparse,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from guided_point_browser import serve
def main():
 a=argparse.ArgumentParser();a.add_argument("out",type=Path);a.add_argument("fine",type=Path);a.add_argument("coarse",type=Path);a.add_argument("oversized",type=Path);a.add_argument("chrome");p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 with serve(Path(__file__).resolve().parents[1],out) as url,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=p.chrome,headless=True,args=["--no-sandbox","--no-proxy-server"]);c=b.new_context(viewport={"width":1600,"height":1000},accept_downloads=True);page=c.new_page();l=page.locator;page.goto(url+"/grid-support");l("#lang").select_option("zh-CN")
  l("#source").set_input_files(p.fine.resolve());l("#csvSetup").wait_for(state="visible");l("#csvZensus").click();l("#csvScope").fill("[42820,35190,42850,35200]");l("#confirm").check();l("#csvConfirmed").check();l("#run").click();l("#results").wait_for(state="visible");l("#csOpen").click();l("#csCoarseInput summary").click()
  l("#csCoarseFile").set_input_files(p.oversized.resolve());page.get_by_text("选中文件读取失败",exact=False).wait_for()
  l("#csPreset").click();l("#csIndicator").fill("Vor1919");l("#csUnit").fill("buildings");l("#csDate").fill("2022-05-15");l("#csReference").fill("Destatis");l("#csConfirm").check()
  assert l("#csRun").is_disabled() and l("#csVerify").is_disabled() and l("#csJSON").is_disabled();assert "读取失败" in l("#csFileStates").inner_text();page.screenshot(path=out/"blocked.png")
  l("#csCoarseFile").set_input_files(p.coarse.resolve());page.get_by_text(p.coarse.name,exact=True).wait_for();l("#csConfirm").check();assert l("#csRun").is_enabled();l("#csRun").click();page.get_by_text("核对完成。",exact=True).wait_for()
  l("#csCoarseFile").set_input_files(p.oversized.resolve());page.get_by_text("选中文件读取失败",exact=False).wait_for();l('[data-clear-file="coarse"]').click();l("#csConfirm").check();assert l("#csRun").is_enabled();assert l("#csCoarseFile").input_value()==""
  # invalid UTF8 selected optional pair cannot be silently ignored
  l("#csPairInput summary").click();l("#csPairFile").set_input_files({"name":"bad.json","mimeType":"application/json","buffer":b"\xff"});page.get_by_text("选中文件读取失败",exact=False).wait_for();l("#csConfirm").check();assert l("#csRun").is_disabled();l('[data-clear-file="pair"]').click();l("#csConfirm").check();assert l("#csRun").is_enabled();b.close()
 print("PASS optional file rejection, configuration change, valid reselect, explicit clear")
if __name__=="__main__":main()
