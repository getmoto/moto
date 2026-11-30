#!/usr/bin/env python
"""Scrape web-based docs for AWS managed ConfigRule info and convert to JSON.

Invocation:  ./pull_down_aws_managed_rules.py
    - Install ../requirements-tests.txt packages to ensure the lxml package
      is installed.
    - Execute from the moto/scripts directory.
    - To track progress, use the "-v" command line switch.
    - MANAGED_RULES_OUTPUT_FILENAME is the variable with the output filename.
      The file is overwritten when this script is successfully run.

    NOTE:  This script takes a while to scrape all the web pages.  The
    scraping could be parallelized, but since this script might only be
    run once every couple of months, it wasn't worth the complexity.

Summary:
    An initial web page is parsed to obtain the links for all the other
    docs for AWS managed config rules.  Each of those links are parsed
    and the needed info is written to a JSON file.

    The JSON output will look as follows:

    {
        "ManagedRules": [
            {
                "ACCESS_KEYS_ROTATED": {
                    "AWS Region": "All supported AWS regions",
                    "Parameters": [
                        {
                            "Default": "90",
                            "Name": "maxAccessKeyAgeType",
                            "Optional": false,
                            "Type": "intDefault"
                            }
                    ],
                    "Trigger type": "Periodic"
                    "Resource type:  "AWS::IAM::User"
                },
            },
            ...
        ]
    }
"""

import argparse

import json
import sys

import marko
import requests
from marko.block import Document, Heading, Paragraph, List, ListItem
from marko.parser.inline import Link, Literal, StrongEmphasis, RawText

MANAGED_RULES_OUTPUT_FILENAME = "../moto/config/resources/aws_managed_rules.json"

AWS_CONFIG_MANAGED_RULES_URL_START = (
    "https://docs.aws.amazon.com/config/latest/developerguide/"
)

LIST_OF_RULES_URL = "managed-rules-by-aws-config.md"


def extract_managed_rule_info(page_content: Document, rule_name: str):
    """Return dict of qualifiers/rules extracted from web page.

    An example of the html that's being processed:

    <div id="main-content" class="awsui-util-container">
    ...

    <h1 class="topictitle" id="access-keys-rotated">access-keys-rotated</h1>
    <p><b>Identifier:</b> ACCESS_KEYS_ROTATED</p>
    <p><b>Resource Types:</b> AWS::IAM::User</p>
    <p><b>Trigger type:</b> Periodic</p>
    <p><b>AWS Region:</b> All supported AWS regions except Middle East (UAE),
        Asia Pacific (Hyderabad), Asia Pacific (Melbourne), Israel (Tel Aviv),
        Europe (Spain), Europe (Zurich) Region</p>
    <p><b>Parameters:</b></p>
    <div class="variablelist">
    <dl>
        <dt><span class="term">maxAccessKeyAge</span></dt>
        <dt><span class="term">Type: int</span></dt>
        <dt><span class="term">Default: 90</span></dt>
          <dd>
             <p>Maximum number of days without rotation. Default 90.</p>
          </dd>
      </dl>

    ...
    </div>
    """
    rule_info = {}
    parameters = []

    # skip everything that comes before the identifier
    found_identifier = False
    found_parameters = False

    for child in page_content.children:
        if isinstance(child, Paragraph):
            if isinstance(child.children[0], StrongEmphasis):
                title = child.children[0]
                if isinstance(title.children[0], RawText) and title.children[0].children == "Identifier:":
                    found_identifier = True
                if not found_identifier:
                    continue

                # Process the regular attributes
                value = ""
                for child_value in child.children[1:]:
                    if isinstance(child_value, (Literal, RawText)):
                        value += child_value.children
                    else:
                        # Most paragraph end in an empty line, we can ignore that
                        pass
                # Strip the trailing ':'
                rule_info[title.children[0].children.rstrip(":")] = value.strip()

                # Process the parameters
                if isinstance(title.children[0], RawText) and title.children[0].children == "Parameters:":
                    found_parameters = True
                    continue

            if found_parameters:
                parameter = {}
                # Example values:
                #   maxAccessKeyAgeType: intDefault: 90
                #   MasterAccountId (Optional)Type: String
                text = child.children[0].children
                name = text.split()[0]

                if "Optional" in text:
                    parameter["Optional"] = True
                else:
                    # Remove 'Type:'
                    name = name[:-5]
                    parameter["Optional"] = False

                parameter["Name"] = name

                if "Default: " in text:
                    parameter["Default"] = text.split("Default: ")[-1]
                if "Type: " in text:
                    parameter["Type"] = text.split("Default: ")[0].split("Type: ")[-1]

                if parameter["Name"]:
                    parameters.append(parameter)

        if isinstance(child, Heading):
            # We've overshot - there is no usable information after the next heading
            found_identifier = False
            found_parameters = False

    rule_info["Parameters"] = parameters
    return rule_info


def process_cmdline_args():
    """Return parsed command line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "Scrape web pages with AWS config rules and merge results to "
            f"create the JSON file {MANAGED_RULES_OUTPUT_FILENAME}"
        )
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="Report on progress"
    )
    return parser.parse_args()


def main():
    """Create a JSON file containing info pulled from AWS online docs."""
    args = process_cmdline_args()

    # Get the list of links for all the services.
    page = requests.get(AWS_CONFIG_MANAGED_RULES_URL_START + LIST_OF_RULES_URL)
    document = marko.parse(page.text)

    links: list[Link] = []

    for child in document.children:
        if isinstance(child, List):
            for list_item in child.children:
                if isinstance(list_item, ListItem) and len(list_item.children) == 1:
                    if isinstance(list_item.children[0], Paragraph):
                        paragraph: Paragraph = list_item.children[0]
                        for link in paragraph.children:
                            if isinstance(link, Link):
                                links.append(link)

    if len(links) < 300:
        print(
            f"ERROR: Found {len(links)} links to managed rules, expected "
            "over 300 links",
            file=sys.stderr,
        )
        sys.exit(1)

    # From each linked page, extract the id, region, trigger type and parameter
    # information.
    managed_rules = {"ManagedRules": {}}
    for link in links:
        if args.verbose:
            print(f"Extracting from {link.children[0].children} ...")
        page = requests.get(AWS_CONFIG_MANAGED_RULES_URL_START + link.dest)
        rule_name = link.children[0].children
        rules = extract_managed_rule_info(marko.parse(page.text), rule_name)

        rule_id = rules.pop("Identifier")
        managed_rules["ManagedRules"][rule_id] = rules

    # Create a JSON file with the extracted managed rule info.
    with open(MANAGED_RULES_OUTPUT_FILENAME, "w", encoding="utf-8") as fhandle:
        json.dump(managed_rules, fhandle, sort_keys=True, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
