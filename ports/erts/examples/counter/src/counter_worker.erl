%% SPDX-License-Identifier: Apache-2.0
-module(counter_worker).
-behaviour(gen_server).
-export([start_link/1,init/1,handle_call/3,handle_cast/2,handle_info/2]).
start_link(Initial) -> gen_server:start_link({local,?MODULE},?MODULE,Initial,[]).
init(Initial) -> {ok,Initial}.
handle_call({add,N},_,Value) -> {reply,Value+N,Value+N};
handle_call(get,_,Value) -> {reply,Value,Value}.
handle_cast(_,Value) -> {noreply,Value}.
handle_info(_,Value) -> {noreply,Value}.
